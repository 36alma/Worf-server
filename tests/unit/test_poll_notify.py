"""Szavazás értesítések: aktiválás, lezárás és szavazó token kiadás (sqlite-on, a csatornák mockolva)."""
import datetime
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from jinja2 import Environment, StrictUndefined, select_autoescape
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from conf.notifiers.structures.poll.poll_activated import PollActivated  # noqa: E402
from conf.notifiers.structures.poll.poll_closed import PollClosed  # noqa: E402
from conf.notifiers.structures.poll.vote_token_issued import VoteTokenIssued  # noqa: E402
from core import config  # noqa: E402
from db.base import Base  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.permissions.role_model import Role  # noqa: E402
from models.poll.poll import Poll  # noqa: E402
from models.poll.poll_options import PollOption  # noqa: E402
from models.user.user_model import User  # noqa: E402
from models.vote.vote import Vote  # noqa: E402
from models.vote.vote_participation import VoteParticipation  # noqa: E402
from models.vote.vote_token import VoteToken  # noqa: E402
from services.poll import PollServices  # noqa: E402
from services.poll.utils import notify as notify_module  # noqa: E402
from services.poll.utils.create import create_poll as create_poll_module  # noqa: E402
from services.poll.utils.create import create_poll_option as create_option_module  # noqa: E402
from services.poll.utils.get import get_poll as get_poll_module  # noqa: E402
from services.poll.utils.modify import modify_poll as modify_poll_module  # noqa: E402
from services.vote.utils import vote_token as vote_token_module  # noqa: E402
from services.vote import VoteServices  # noqa: E402

IP = "127.0.0.1"
APP_DIR = Path(__file__).resolve().parents[2] / "app"
ACTOR = uuid.uuid4()
svc = PollServices()


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[uuid.UUID, MagicMock]]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    models = (Role, User, Groups, GroupRoles, GroupMembers, Poll, PollOption, VoteParticipation, Vote, VoteToken)
    names = {m.__tablename__ for m in models}
    Base.metadata.create_all(engine, tables=[t for t in Base.metadata.sorted_tables if t.name in names])
    factory = sessionmaker(bind=engine)
    for module in (create_poll_module, create_option_module, modify_poll_module, get_poll_module, vote_token_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    notifiers_cls = MagicMock(return_value=AsyncMock())
    monkeypatch.setattr(notify_module, "Notifiers", notifiers_cls)
    monkeypatch.setattr(notify_module, "GetGroupName", lambda ip, group_id: "Teszt csoport")
    gid = uuid.uuid4()
    with factory() as s, s.begin():
        s.add(Groups(id=gid, name="Teszt csoport"))
    yield gid, notifiers_cls
    engine.dispose()


def _members(gid: uuid.UUID, count: int) -> list[uuid.UUID]:
    """A csoporttagok (sqlite-ban nincs FK-kényszer, így a felhasználó-rekord nem kell)."""
    ids = [uuid.uuid4() for _ in range(count)]
    factory = modify_poll_module.SessionLocal
    with factory() as s, s.begin():
        s.add_all([GroupMembers(group_id=gid, user_id=user_id) for user_id in ids])
    return ids


def _draft(gid: uuid.UUID, **kwargs: object) -> uuid.UUID:
    poll_id = svc.create_poll(
        IP, group_id=gid, created_by=None, question="Mikor találkozunk?", options=["Hétfő", "Kedd"],
        **kwargs)  # type: ignore[arg-type]
    return poll_id


def _sent(notifiers_cls: MagicMock) -> list[object]:
    return [call.kwargs["message_obj"] for call in notifiers_cls.call_args_list]


def test_activate_notifies_all_members_with_context(env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    members = _members(gid, 3)
    poll_id = _draft(gid, allow_multiple=True, max_choices=2, is_anonymous=True)

    svc.activate_poll(IP, poll_id, gid, members[0])

    assert notifiers_cls.call_count == 1
    _, kwargs = notifiers_cls.call_args
    assert kwargs["types"] == ["mail", "push", "telegram"]
    message = kwargs["message_obj"]
    assert isinstance(message, PollActivated)
    assert message.Type == "PollActivated"
    assert message.required_group_permission == "group.poll.vote"
    assert set(message.receiver_user_id) == set(members)  # type: ignore[arg-type]
    assert message.context.group_id == gid
    assert message.context.entity_type == "poll"
    assert message.context.entity_id == poll_id
    assert message.context.actor_user_id == members[0]
    assert message.context.dedupe_key == f"poll.activated:{poll_id}"
    assert message.data["question"] == "Mikor találkozunk?"
    assert message.data["group_name"] == "Teszt csoport"
    assert message.data["choice_rule"] == "legfeljebb 2 opció"
    assert message.data["anonymity"] == "anonim"


def test_close_notifies_members_with_poll_closed(env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    members = _members(gid, 2)
    poll_id = _draft(gid)
    svc.activate_poll(IP, poll_id, gid, ACTOR)
    notifiers_cls.reset_mock()

    svc.close_poll(IP, poll_id, gid, ACTOR)

    assert notifiers_cls.call_count == 1
    message = _sent(notifiers_cls)[0]
    assert isinstance(message, PollClosed)
    assert message.required_group_permission == "group.poll.read"
    assert set(message.receiver_user_id) == set(members)  # type: ignore[arg-type]
    assert message.context.actor_user_id == ACTOR
    assert message.context.dedupe_key == f"poll.closed:{poll_id}"


def test_issue_token_notifies_only_the_target_and_never_contains_the_token(
        env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    members = _members(gid, 2)
    poll_id = _draft(gid)
    svc.activate_poll(IP, poll_id, gid, ACTOR)
    notifiers_cls.reset_mock()

    token, expires_at = VoteServices.issue_token(IP, poll_id, gid, members[1], ACTOR)

    assert notifiers_cls.call_count == 1
    message = _sent(notifiers_cls)[0]
    assert isinstance(message, VoteTokenIssued)
    assert message.required_group_permission is None
    assert message.receiver_user_id == [members[1]]
    assert message.context.actor_user_id == ACTOR
    assert message.context.dedupe_key == f"poll.vote_token:{poll_id}"
    assert message.data["expires_at"] == expires_at.astimezone(
        config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")

    lookup_id, _, secret = token.partition(".")
    assert lookup_id and secret
    haystacks = [str(vars(message)), str(message.data), str(message.context), repr(message.context)]
    for haystack in haystacks:
        assert token not in haystack
        assert secret not in haystack
        assert lookup_id not in haystack


def test_notifier_failure_does_not_break_activate_close_or_issue(
        env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    members = _members(gid, 2)
    notifiers_cls.side_effect = RuntimeError("csatorna leállt")
    poll_id = _draft(gid)

    svc.activate_poll(IP, poll_id, gid, ACTOR)
    VoteServices.issue_token(IP, poll_id, gid, members[0], ACTOR)
    svc.close_poll(IP, poll_id, gid, ACTOR)

    assert notifiers_cls.call_count == 3
    assert svc.get_poll(IP, poll_id, gid)["status"] == "CLOSED"


def test_failed_service_call_sends_nothing(env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    members = _members(gid, 2)
    poll_id = _draft(gid)
    svc.activate_poll(IP, poll_id, gid, ACTOR)
    notifiers_cls.reset_mock()

    with pytest.raises(HTTPException):
        svc.activate_poll(IP, poll_id, gid, ACTOR)  # már aktív
    svc.close_poll(IP, poll_id, gid, ACTOR)
    notifiers_cls.reset_mock()
    with pytest.raises(HTTPException):
        VoteServices.issue_token(IP, poll_id, gid, members[0], ACTOR)  # lezárt szavazásra nem adható token
    with pytest.raises(HTTPException):
        svc.close_poll(IP, poll_id, gid, ACTOR)  # már lezárt

    assert notifiers_cls.call_count == 0


def test_poll_without_members_sends_nothing(env: tuple[uuid.UUID, MagicMock]) -> None:
    gid, notifiers_cls = env
    poll_id = _draft(gid)

    svc.activate_poll(IP, poll_id, gid, ACTOR)

    assert notifiers_cls.call_count == 0


@pytest.mark.parametrize(("allow_multiple", "max_choices", "expected"), [
    (False, None, "egy opció"),
    (True, 3, "legfeljebb 3 opció"),
    (True, None, "tetszőleges számú opció"),
])
def test_choice_rule_text(allow_multiple: bool, max_choices: int | None, expected: str) -> None:
    message = PollActivated(receiver_user_id=[], question="q", group_name="g", allow_multiple=allow_multiple,
                            max_choices=max_choices, is_anonymous=False)
    assert message.choice_rule == expected
    assert message.anonymity == "nem anonim"


def test_token_expiry_is_formatted_in_local_time() -> None:
    expires = datetime.datetime(2030, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)
    message = VoteTokenIssued(receiver_user_id=[], question="q", group_name="g", expires_at=expires)
    local = expires.astimezone(config.Timezone_OBJ)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", message.expires_at)
    assert message.expires_at == local.strftime("%Y-%m-%d %H:%M:%S")


@pytest.mark.parametrize(("message", "templates"), [
    (
        PollActivated(receiver_user_id=[], question="Kérdés?", group_name="Csoport", allow_multiple=False,
                      max_choices=None, is_anonymous=True),
        ("MAIL/POLL/pollactivated.html", "PUSH/POLL/pollactivated.json",
         "TELEGRAM/POLL/pollactivated/pollactivated.json"),
    ),
    (
        PollClosed(receiver_user_id=[], question="Kérdés?", group_name="Csoport"),
        ("MAIL/POLL/pollclosed.html", "PUSH/POLL/pollclosed.json", "TELEGRAM/POLL/pollclosed/pollclosed.json"),
    ),
    (
        VoteTokenIssued(receiver_user_id=[], question="Kérdés?", group_name="Csoport",
                        expires_at=datetime.datetime(2030, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)),
        ("MAIL/POLL/votetokenissued.html", "PUSH/POLL/votetokenissued.json",
         "TELEGRAM/POLL/votetokenissued/votetokenissued.json"),
    ),
])
def test_templates_render_with_strict_undefined(message: object, templates: tuple[str, str, str]) -> None:
    """Minden csatorna sablonja renderelhető a típus `data` kontextusából (hiányzó változó nem maradhat)."""
    from conf.notifiers.structures.base import BaseNotifier

    assert isinstance(message, BaseNotifier)
    env = Environment(undefined=StrictUndefined, autoescape=select_autoescape(["html", "xml"]))
    context = {**message.data, "app_name": "Worf"}
    mail_path, push_path, telegram_path = (APP_DIR / "conf/templates/notifiers" / rel for rel in templates)
    assert mail_path.is_file() and push_path.is_file() and telegram_path.is_file()
    rendered_mail = env.from_string(mail_path.read_text(encoding="utf-8")).render(**context)
    assert "Kérdés?" in rendered_mail
    env.from_string(push_path.read_text(encoding="utf-8")).render(**context)
    env.from_string(telegram_path.read_text(encoding="utf-8")).render(**context)
