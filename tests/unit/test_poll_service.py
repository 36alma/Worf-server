"""PollServices CRUD és életciklus tesztek in-memory sqlite-on."""
import importlib
import uuid
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import PollStatus  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.permissions.role_model import Role  # noqa: E402
from models.user.user_model import User  # noqa: E402
from models.poll.poll import Poll  # noqa: E402
from models.poll.poll_options import PollOption  # noqa: E402
from models.vote.vote import Vote  # noqa: E402
from models.vote.vote_participation import VoteParticipation  # noqa: E402
from models.vote.vote_token import VoteToken  # noqa: E402
from services.poll import PollServices  # noqa: E402
from services.poll.utils.create import create_poll as create_poll_module  # noqa: E402
from services.poll.utils.create import create_poll_option as create_option_module  # noqa: E402
from services.poll.utils.delete import delete_poll as delete_poll_module  # noqa: E402
from services.poll.utils.delete import delete_poll_option as delete_option_module  # noqa: E402
from services.poll.utils.get import get_poll as get_poll_module  # noqa: E402
from services.poll.utils.modify import modify_poll as modify_poll_module  # noqa: E402
from services.poll.utils.modify import modify_poll_option as modify_option_module  # noqa: E402

IP = "127.0.0.1"
ACTOR = uuid.uuid4()
svc = PollServices()


@pytest.fixture(autouse=True)
def _no_real_notifications(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    """Az életciklus és a token kiadás értesítései ne menjenek ki valódi csatornákra (és ne nyissanak DB-kapcsolatot)."""
    notify_module = importlib.import_module("services.poll.utils.notify")
    notifiers_cls = MagicMock(return_value=AsyncMock())
    monkeypatch.setattr(notify_module, "Notifiers", notifiers_cls)
    monkeypatch.setattr(notify_module, "GetGroupName", lambda ip, group_id: "Teszt csoport")
    yield notifiers_cls


@pytest.fixture()
def group_id(monkeypatch: pytest.MonkeyPatch) -> Iterator[uuid.UUID]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    models = (Role, User, Groups, GroupRoles, GroupMembers, Poll, PollOption, VoteParticipation, Vote, VoteToken)
    names = {m.__tablename__ for m in models}
    Base.metadata.create_all(engine, tables=[t for t in Base.metadata.sorted_tables if t.name in names])
    factory = sessionmaker(bind=engine)
    for module in (create_poll_module, create_option_module, delete_poll_module, delete_option_module,
                   get_poll_module, modify_poll_module, modify_option_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    gid = uuid.uuid4()
    with factory() as s, s.begin():
        s.add(Groups(id=gid, name="g"))
    yield gid
    engine.dispose()


def _new(gid: uuid.UUID, **kw: object) -> uuid.UUID:
    return svc.create_poll(IP, group_id=gid, created_by=None, question=" Mikor? ", options=["A", "B", "C"], **kw)  # type: ignore[arg-type]


def test_create_get_and_list(group_id: uuid.UUID) -> None:
    poll_id = _new(group_id)
    poll = svc.get_poll(IP, poll_id, group_id)
    assert poll["question"] == "Mikor?" and poll["status"] == "DRAFT"
    assert [(o["text"], o["position"]) for o in poll["options"]] == [("A", 1), ("B", 2), ("C", 3)]
    assert poll["options"][0]["votes"] == []
    assert [p["id"] for p in svc.list_polls(IP, group_id)] == [poll_id]
    assert svc.list_polls(IP, group_id, PollStatus.ACTIVE) == []
    assert svc.list_polls(IP, group_id)[0]["option_count"] == 3


def test_create_validation(group_id: uuid.UUID) -> None:
    for kwargs in ({"question": " "}, {"options": ["a", "A"]}, {"max_choices": 3}, {"allow_multiple": True, "max_choices": 1}):
        base: dict[str, object] = {"group_id": group_id, "created_by": None, "question": "q"}
        with pytest.raises(HTTPException):
            svc.create_poll(IP, **{**base, **kwargs})  # type: ignore[arg-type]


def test_other_group_cannot_see_poll(group_id: uuid.UUID) -> None:
    poll_id = _new(group_id)
    with pytest.raises(HTTPException) as exc:
        svc.get_poll(IP, poll_id, uuid.uuid4())
    assert exc.value.status_code == 404


def test_lifecycle(group_id: uuid.UUID) -> None:
    poll_id = svc.create_poll(IP, group_id=group_id, created_by=None, question="q", options=["A"])
    with pytest.raises(HTTPException):  # kevés opció
        svc.activate_poll(IP, poll_id, group_id, ACTOR)
    svc.add_option(IP, poll_id, group_id, "B")
    with pytest.raises(HTTPException):  # ismétlődő
        svc.add_option(IP, poll_id, group_id, "b")
    with pytest.raises(HTTPException):  # nem aktív szavazás nem zárható
        svc.close_poll(IP, poll_id, group_id, ACTOR)
    svc.activate_poll(IP, poll_id, group_id, ACTOR)
    with pytest.raises(HTTPException):  # aktívhoz nem vehető fel opció
        svc.add_option(IP, poll_id, group_id, "C")
    with pytest.raises(HTTPException):
        svc.activate_poll(IP, poll_id, group_id, ACTOR)
    svc.close_poll(IP, poll_id, group_id, ACTOR)
    poll = svc.get_poll(IP, poll_id, group_id)
    assert poll["status"] == "CLOSED" and poll["closed_at"] is not None
    assert [len(o["votes"]) for o in poll["options"]] == [0, 0]
    with pytest.raises(HTTPException):
        svc.modify_poll(IP, poll_id, group_id, show_results_before_close=True)


def test_modify_rules(group_id: uuid.UUID) -> None:
    poll_id = _new(group_id)
    assert svc.modify_poll(IP, poll_id, group_id, question="Új?", allow_multiple=True, max_choices=2) == [
        "question", "allow_multiple", "max_choices"]
    assert svc.modify_poll(IP, poll_id, group_id, question="Új?") == []
    assert svc.modify_poll(IP, poll_id, group_id, clear_max_choices=True) == ["max_choices"]
    svc.modify_poll(IP, poll_id, group_id, max_choices=3)
    assert svc.modify_poll(IP, poll_id, group_id, allow_multiple=False) == ["allow_multiple", "max_choices"]
    with pytest.raises(HTTPException):
        svc.modify_poll(IP, poll_id, group_id, max_choices=2)
    svc.activate_poll(IP, poll_id, group_id, ACTOR)
    assert svc.modify_poll(IP, poll_id, group_id, show_results_before_close=True) == ["show_results_before_close"]
    with pytest.raises(HTTPException):
        svc.modify_poll(IP, poll_id, group_id, question="Más?")
    assert "votes" in svc.get_poll(IP, poll_id, group_id)["options"][0]


def test_activate_rejects_max_choices_above_option_count(group_id: uuid.UUID) -> None:
    poll_id = svc.create_poll(IP, group_id=group_id, created_by=None, question="q", options=["A", "B"],
                              allow_multiple=True, max_choices=3)
    with pytest.raises(HTTPException):
        svc.activate_poll(IP, poll_id, group_id, ACTOR)


def test_option_modify_reorder_delete(group_id: uuid.UUID) -> None:
    poll_id = _new(group_id)
    ids = [uuid.UUID(o["id"]) for o in svc.get_poll(IP, poll_id, group_id)["options"]]
    assert svc.modify_option(IP, poll_id, group_id, ids[0], "Z") is True
    assert svc.modify_option(IP, poll_id, group_id, ids[0], "Z") is False
    with pytest.raises(HTTPException):
        svc.modify_option(IP, poll_id, group_id, ids[0], "b")
    svc.reorder_options(IP, poll_id, group_id, [ids[2], ids[0], ids[1]])
    assert [uuid.UUID(o["id"]) for o in svc.get_poll(IP, poll_id, group_id)["options"]] == [ids[2], ids[0], ids[1]]
    with pytest.raises(HTTPException):
        svc.reorder_options(IP, poll_id, group_id, [ids[0], ids[1]])
    assert svc.delete_option(IP, poll_id, group_id, ids[1]) is True
    with pytest.raises(HTTPException):
        svc.delete_option(IP, poll_id, group_id, ids[1])
    svc.activate_poll(IP, poll_id, group_id, ACTOR)
    with pytest.raises(HTTPException):
        svc.delete_option(IP, poll_id, group_id, ids[0])
    with pytest.raises(HTTPException):
        svc.modify_option(IP, poll_id, group_id, ids[0], "Y")


def test_delete_poll_cascades(group_id: uuid.UUID) -> None:
    poll_id = _new(group_id)
    assert svc.delete_poll(IP, poll_id, group_id) is True
    with pytest.raises(HTTPException):
        svc.get_poll(IP, poll_id, group_id)
    with pytest.raises(HTTPException):
        svc.delete_poll(IP, poll_id, group_id)


# --- szavazás leadása ---------------------------------------------------------------------------

from services.vote import VoteServices  # noqa: E402
from services.vote.utils import cast_vote as cast_vote_module  # noqa: E402


@pytest.fixture()
def voter(group_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    factory = create_poll_module.SessionLocal
    monkeypatch.setattr(cast_vote_module, "SessionLocal", factory)
    uid = uuid.uuid4()
    with factory() as s, s.begin():
        s.add(User(id=uid, username="v", email="v@example.com", password="x", is_active=True))
    return uid


def _active(gid: uuid.UUID, **kw: object) -> tuple[uuid.UUID, list[uuid.UUID]]:
    poll_id = _new(gid, **kw)
    svc.activate_poll(IP, poll_id, gid, ACTOR)
    return poll_id, [uuid.UUID(o["id"]) for o in svc.get_poll(IP, poll_id, gid)["options"]]


def test_vote_single_choice_and_double_vote(group_id: uuid.UUID, voter: uuid.UUID) -> None:
    poll_id, ids = _active(group_id, show_results_before_close=True)
    with pytest.raises(HTTPException):  # egyválasztósnál csak 1
        VoteServices.cast_vote(IP, poll_id, group_id, voter, ids[:2])
    VoteServices.cast_vote(IP, poll_id, group_id, voter, [ids[1]])
    with pytest.raises(HTTPException) as exc:
        VoteServices.cast_vote(IP, poll_id, group_id, voter, [ids[0]])
    assert exc.value.status_code == 409
    poll = svc.get_poll(IP, poll_id, group_id, viewer_id=voter)
    assert [len(o["votes"]) for o in poll["options"]] == [0, 1, 0]
    assert poll["has_voted"] is True and poll["total_voters"] == 1


def test_vote_rules(group_id: uuid.UUID, voter: uuid.UUID) -> None:
    draft = _new(group_id)
    draft_ids = [uuid.UUID(o["id"]) for o in svc.get_poll(IP, draft, group_id)["options"]]
    with pytest.raises(HTTPException):  # DRAFT-ra nem lehet
        VoteServices.cast_vote(IP, draft, group_id, voter, [draft_ids[0]])
    poll_id, ids = _active(group_id, allow_multiple=True, max_choices=2)
    other, other_ids = _active(group_id)
    for bad in ([], [ids[0], ids[0]], ids, [other_ids[0]]):
        with pytest.raises(HTTPException):
            VoteServices.cast_vote(IP, poll_id, group_id, voter, bad)
    VoteServices.cast_vote(IP, poll_id, group_id, voter, ids[:2])
    svc.close_poll(IP, poll_id, group_id, ACTOR)
    assert [len(o["votes"]) for o in svc.get_poll(IP, poll_id, group_id)["options"]] == [1, 1, 0]
    with pytest.raises(HTTPException):  # lezárt szavazásra sem
        VoteServices.cast_vote(IP, poll_id, group_id, voter, [ids[2]])


def test_get_poll_votes_have_encrypted_user_id_and_name(group_id: uuid.UUID, voter: uuid.UUID) -> None:
    from services.user.utils.get.user_id_corver import UserID
    poll_id, ids = _active(group_id, allow_multiple=True, show_results_before_close=True)
    VoteServices.cast_vote(IP, poll_id, group_id, voter, ids[:2])
    poll = svc.get_poll(IP, poll_id, group_id)
    votes = [v for o in poll["options"] for v in o["votes"]]
    assert len(votes) == 2
    for v in votes:
        assert v["userid"] != str(voter)
        assert UserID().decode(v["userid"]) == voter
        assert v["name"] == "v"  # nincs full_name -> username
    assert votes[0]["userid"] == votes[1]["userid"]  # egy válaszon belül userenként egy token


def test_anonymous_vote_has_no_user(group_id: uuid.UUID, voter: uuid.UUID) -> None:
    poll_id, ids = _active(group_id, is_anonymous=True)
    VoteServices.cast_vote(IP, poll_id, group_id, voter, [ids[0]])
    with cast_vote_module.SessionLocal() as s:
        votes = s.query(Vote).all()
        assert len(votes) == 1 and votes[0].user_id is None
        assert s.query(VoteParticipation).count() == 1
    with pytest.raises(HTTPException):
        VoteServices.cast_vote(IP, poll_id, group_id, voter, [ids[1]])
    svc.close_poll(IP, poll_id, group_id, ACTOR)
    shown = [v for o in svc.get_poll(IP, poll_id, group_id)["options"] for v in o["votes"]]
    assert len(shown) == 1 and shown[0]["userid"] is None and shown[0]["name"] is None


# --- szavazó token ------------------------------------------------------------------------------

from services.vote.utils import vote_token as vote_token_module  # noqa: E402


@pytest.fixture()
def member(group_id: uuid.UUID, voter: uuid.UUID, monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    factory = create_poll_module.SessionLocal
    monkeypatch.setattr(vote_token_module, "SessionLocal", factory)
    with factory() as s, s.begin():
        s.add(GroupMembers(group_id=group_id, user_id=voter))
    return voter


def test_token_vote_happy_path_and_single_use(group_id: uuid.UUID, member: uuid.UUID) -> None:
    poll_id, ids = _active(group_id, show_results_before_close=True)
    token, _ = VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)
    with cast_vote_module.SessionLocal() as s:
        stored = s.query(VoteToken).one()
        assert token.split(".")[1] not in stored.token_hash and stored.token_hash.startswith("$argon2")
    with pytest.raises(HTTPException) as exc:  # hibás opció nem égeti el a tokent
        VoteServices.cast_vote_with_token(IP, token, [uuid.uuid4()])
    assert exc.value.status_code == 422
    VoteServices.cast_vote_with_token(IP, token, [ids[0]])
    assert [len(o["votes"]) for o in svc.get_poll(IP, poll_id, group_id)["options"]] == [1, 0, 0]
    with pytest.raises(HTTPException) as exc:
        VoteServices.cast_vote_with_token(IP, token, [ids[1]])
    assert exc.value.status_code == 401


def test_token_rejections(group_id: uuid.UUID, member: uuid.UUID) -> None:
    poll_id, ids = _active(group_id)
    token, _ = VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)
    lookup, secret = token.split(".")
    for bad in ("", "nodot", f"{lookup}.wrong", f"unknown.{secret}"):
        with pytest.raises(HTTPException) as exc:
            VoteServices.cast_vote_with_token(IP, bad, [ids[0]])
        assert exc.value.status_code == 401
    # új kiadás visszavonja a régit
    newer, _ = VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)
    with pytest.raises(HTTPException):
        VoteServices.cast_vote_with_token(IP, token, [ids[0]])
    assert VoteServices.revoke_tokens(IP, poll_id, group_id, member) == 1
    with pytest.raises(HTTPException):
        VoteServices.cast_vote_with_token(IP, newer, [ids[0]])


def test_token_issue_rules(group_id: uuid.UUID, member: uuid.UUID) -> None:
    poll_id, _ids = _active(group_id)
    with pytest.raises(HTTPException):  # nem tag
        VoteServices.issue_token(IP, poll_id, group_id, uuid.uuid4(), ACTOR)
    with pytest.raises(HTTPException):
        VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR, ttl_hours=0)
    svc.close_poll(IP, poll_id, group_id, ACTOR)
    with pytest.raises(HTTPException):
        VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)


def test_token_expired(group_id: uuid.UUID, member: uuid.UUID) -> None:
    poll_id, ids = _active(group_id)
    token, _ = VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)
    import datetime
    with cast_vote_module.SessionLocal() as s, s.begin():
        s.query(VoteToken).update({VoteToken.expires_at: datetime.datetime.now() - datetime.timedelta(hours=1)})
    with pytest.raises(HTTPException) as exc:
        VoteServices.cast_vote_with_token(IP, token, [ids[0]])
    assert exc.value.status_code == 401


def test_token_vote_after_double_vote_by_login(group_id: uuid.UUID, member: uuid.UUID) -> None:
    poll_id, ids = _active(group_id)
    token, _ = VoteServices.issue_token(IP, poll_id, group_id, member, ACTOR)
    VoteServices.cast_vote(IP, poll_id, group_id, member, [ids[0]])
    with pytest.raises(HTTPException) as exc:
        VoteServices.cast_vote_with_token(IP, token, [ids[1]])
    assert exc.value.status_code == 409
