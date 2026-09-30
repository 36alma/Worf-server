"""Naptáresemény-alapú résztvevő-import: kétlépéses jóváhagyás (4. fázis)."""
import datetime
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    event_attendance_model,
    event_invitation_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
    user_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_participant_module = importlib.import_module("services.minutes.utils.create.participant")
calendar_candidates_module = importlib.import_module("services.minutes.utils.get.calendar_candidates")

IP = "127.0.0.1"


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            meeting_minutes_model.MeetingMinutes.__table__,
            MeetingMinutesTag.__table__,
            meeting_minutes_history_model.MeetingMinutesHistory.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
            event_invitation_model.EventInvitation.__table__,
            event_attendance_model.EventAttendance.__table__,
            user_model.User.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in (
        minutes_module, create_minutes_module, create_participant_module, calendar_candidates_module,
    ):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _make_minutes(service, group_id):
    return service.create(
        ip=IP, group_id=group_id, subject="Előtöltés teszt",
        meeting_date=datetime.datetime.now(datetime.timezone.utc), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def _add_user(session_factory, user_id, username):
    with session_factory() as session:
        with session.begin():
            session.add(user_model.User(
                id=user_id, username=username, email=f"{username}@example.com",
                full_name=username, password="x", is_active=True,
            ))


def test_candidates_lists_invitees_and_attendees_without_writing_participants(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    event_id = uuid.uuid4()
    invited_user = uuid.uuid4()
    attended_user = uuid.uuid4()
    _add_user(session_factory, invited_user, "meghivott")
    _add_user(session_factory, attended_user, "jelenlevo")

    with session_factory() as session:
        with session.begin():
            session.add(event_invitation_model.EventInvitation(
                event_id=event_id, invited_user_id=invited_user, invited_by_user_id=uuid.uuid4(),
                status="PENDING",
            ))
            session.add(event_attendance_model.EventAttendance(
                event_id=event_id, user_id=attended_user, attended=True,
                source="MANUAL", marked_by_user_id=uuid.uuid4(),
            ))

    candidates = service.get_calendar_attendance_candidates(
        ip=IP, minutes_id=minutes_id, group_id=group_id, event_id=event_id)
    by_user = {c.user_id: c for c in candidates}
    assert set(by_user) == {invited_user, attended_user}
    assert by_user[invited_user].invitation_status == "PENDING"
    assert by_user[invited_user].username == "meghivott"
    assert by_user[invited_user].already_participant is False
    assert by_user[attended_user].attended is True

    with session_factory() as session:
        count = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).count()
        assert count == 0


def test_candidates_flags_already_added_participants(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    event_id = uuid.uuid4()
    already_added_user = uuid.uuid4()
    _add_user(session_factory, already_added_user, "mar.hozzaadva")

    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="ATTENDEE",
        actor_user_id=uuid.uuid4(), user_id=already_added_user,
    )
    with session_factory() as session:
        with session.begin():
            session.add(event_invitation_model.EventInvitation(
                event_id=event_id, invited_user_id=already_added_user, invited_by_user_id=uuid.uuid4(),
                status="ACCEPTED",
            ))

    candidates = service.get_calendar_attendance_candidates(
        ip=IP, minutes_id=minutes_id, group_id=group_id, event_id=event_id)
    assert len(candidates) == 1
    assert candidates[0].already_participant is True


def test_confirm_only_adds_selected_users(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    selected_user = uuid.uuid4()
    not_selected_user = uuid.uuid4()

    created = service.confirm_participants_from_event(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        selected_user_ids=[selected_user],
    )
    assert len(created) == 1

    with session_factory() as session:
        participant_user_ids = {
            p.user_id for p in session.query(meeting_participant_model.MeetingParticipant).filter(
                meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).all()
        }
        assert participant_user_ids == {selected_user}
        assert not_selected_user not in participant_user_ids


def test_confirm_does_not_duplicate_existing_participants(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    already_added_user = uuid.uuid4()

    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="ATTENDEE",
        actor_user_id=uuid.uuid4(), user_id=already_added_user,
    )

    created = service.confirm_participants_from_event(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        selected_user_ids=[already_added_user],
    )
    assert created == []

    with session_factory() as session:
        count = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).count()
        assert count == 1
