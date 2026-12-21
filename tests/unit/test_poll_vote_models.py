"""A szavazás (poll/vote) modellek DB-szintű kényszereinek tesztjei: alapértékek, státusz/closed_at,
dupla szavazás, anonimitás, opció-szavazás egyezés, törlési szabályok és a vote token."""
import datetime
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, delete, event, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.permissions.role_model import Role  # noqa: E402
from models.poll.poll import Poll, PollStatus  # noqa: E402
from models.poll.poll_options import PollOption  # noqa: E402
from models.user.user_model import User  # noqa: E402
from models.vote.vote import Vote  # noqa: E402
from models.vote.vote_participation import VoteParticipation  # noqa: E402
from models.vote.vote_token import VoteToken  # noqa: E402


@pytest.fixture()
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    # SQLite-ban az FK-ellenőrzés alapból ki van kapcsolva.
    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    models = (Role, User, Groups, Poll, PollOption, VoteParticipation, Vote, VoteToken)
    names = {m.__tablename__ for m in models}
    Base.metadata.create_all(engine, tables=[t for t in Base.metadata.sorted_tables if t.name in names])
    with sessionmaker(bind=engine)() as s:
        yield s
    engine.dispose()


def _user(s: Session, name: str = "u") -> uuid.UUID:
    uid = uuid.uuid4()
    s.add(User(id=uid, username=name, email=f"{name}@example.com", password="x", is_active=True))
    s.flush()
    return uid


def _poll(s: Session, *, anonymous: bool = False, **fields: object) -> Poll:
    gid = uuid.uuid4()
    s.add(Groups(id=gid, name="g"))
    s.flush()
    poll = Poll(group_id=gid, question="Mikor legyen?", is_anonymous=anonymous, **fields)
    s.add(poll)
    s.flush()
    return poll


def _option(s: Session, poll: Poll, position: int) -> PollOption:
    opt = PollOption(poll_id=poll.id, text=f"opció {position}", position=position)
    s.add(opt)
    s.flush()
    return opt


def _assert_rejected(s: Session, *objs: object) -> None:
    with pytest.raises(IntegrityError):
        s.add_all(objs)
        s.flush()
    s.rollback()


def test_poll_defaults_are_safe(session: Session) -> None:
    poll = _poll(session)
    session.refresh(poll)

    assert poll.status == PollStatus.DRAFT
    assert poll.allow_multiple is False
    assert poll.is_anonymous is False
    assert poll.max_choices is None
    assert poll.closed_at is None
    assert isinstance(poll.created_at, datetime.datetime)


def test_closed_status_and_closed_at_go_together(session: Session) -> None:
    poll = _poll(session)

    poll.status = PollStatus.CLOSED
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()

    poll = _poll(session, status=PollStatus.CLOSED, closed_at=datetime.datetime.now(datetime.timezone.utc))
    assert poll.status == PollStatus.CLOSED

    _assert_rejected(session, Poll(
        group_id=poll.group_id, question="q", status=PollStatus.ACTIVE,
        closed_at=datetime.datetime.now(datetime.timezone.utc)))


def test_max_choices_only_for_multiple_choice(session: Session) -> None:
    poll = _poll(session, allow_multiple=True, max_choices=2)
    assert poll.max_choices == 2

    _assert_rejected(session, Poll(group_id=poll.group_id, question="q", allow_multiple=False, max_choices=2))
    poll = _poll(session, allow_multiple=True)
    _assert_rejected(session, Poll(group_id=poll.group_id, question="q", allow_multiple=True, max_choices=0))


def test_user_can_participate_only_once(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session)
    session.add(VoteParticipation(poll_id=poll.id, user_id=uid))
    session.flush()

    _assert_rejected(session, VoteParticipation(poll_id=poll.id, user_id=uid))


def test_anonymous_vote_cannot_store_user(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session, anonymous=True)
    opt = _option(session, poll, 1)

    _assert_rejected(session, Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=True))

    poll = _poll(session, anonymous=True)
    opt = _option(session, poll, 1)
    vote = Vote(poll_id=poll.id, option_id=opt.id, user_id=None, is_anonymous=True)
    session.add(vote)
    session.flush()
    assert vote.id.version == 4


def test_named_vote_requires_user(session: Session) -> None:
    poll = _poll(session)
    opt = _option(session, poll, 1)

    _assert_rejected(session, Vote(poll_id=poll.id, option_id=opt.id, user_id=None, is_anonymous=False))


def test_vote_anonymity_must_match_poll(session: Session) -> None:
    poll = _poll(session, anonymous=False)
    opt = _option(session, poll, 1)

    # A szavazás nevesített, a szavazat mégis anonimnak vallja magát -> az összetett FK megfogja.
    _assert_rejected(session, Vote(poll_id=poll.id, option_id=opt.id, user_id=None, is_anonymous=True))


def test_poll_anonymity_is_locked_after_votes(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session)
    opt = _option(session, poll, 1)
    session.add(Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=False))
    session.flush()

    with pytest.raises(IntegrityError):
        session.execute(update(Poll).where(Poll.id == poll.id).values(is_anonymous=True))
    session.rollback()


def test_vote_option_must_belong_to_same_poll(session: Session) -> None:
    uid = _user(session)
    poll_a = _poll(session)
    poll_b = _poll(session)
    opt_b = _option(session, poll_b, 1)

    _assert_rejected(session, Vote(poll_id=poll_a.id, option_id=opt_b.id, user_id=uid, is_anonymous=False))


def test_same_option_cannot_be_voted_twice_by_named_user(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session, allow_multiple=True)
    opt = _option(session, poll, 1)
    session.add(Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=False))
    session.flush()

    _assert_rejected(session, Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=False))


def test_option_position_is_unique_per_poll(session: Session) -> None:
    poll = _poll(session)
    _option(session, poll, 1)

    _assert_rejected(session, PollOption(poll_id=poll.id, text="másik", position=1))


def test_voted_option_cannot_be_deleted_but_poll_delete_cascades(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session)
    opt = _option(session, poll, 1)
    _option(session, poll, 2)
    session.add_all([
        Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=False),
        VoteParticipation(poll_id=poll.id, user_id=uid),
    ])
    session.flush()

    with pytest.raises(IntegrityError):
        session.execute(delete(PollOption).where(PollOption.id == opt.id))
    session.rollback()

    uid = _user(session)
    poll = _poll(session)
    opt = _option(session, poll, 1)
    session.add_all([
        Vote(poll_id=poll.id, option_id=opt.id, user_id=uid, is_anonymous=False),
        VoteParticipation(poll_id=poll.id, user_id=uid),
    ])
    session.flush()
    session.execute(delete(Poll).where(Poll.id == poll.id))
    session.expunge_all()

    for model in (PollOption, Vote, VoteParticipation):
        assert session.scalar(select(func.count()).select_from(model).where(model.poll_id == poll.id)) == 0


def test_vote_token_is_bound_to_poll_and_user(session: Session) -> None:
    uid = _user(session)
    poll = _poll(session)
    expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    token = VoteToken(poll_id=poll.id, user_id=uid, lookup_id="abc", token_hash="$argon2id$...", expires_at=expires)
    session.add(token)
    session.flush()
    session.refresh(token)

    assert token.used_at is None and token.revoked_at is None
    assert isinstance(token.created_at, datetime.datetime)

    _assert_rejected(session, VoteToken(
        poll_id=poll.id, user_id=uid, lookup_id="abc", token_hash="x", expires_at=expires))


def test_poll_status_check_rejects_unknown_value(session: Session) -> None:
    poll = _poll(session)
    with pytest.raises(IntegrityError):
        session.execute(update(Poll).where(Poll.id == poll.id).values(status="OPEN"))
    session.rollback()
