"""Naptáresemény-alapú résztvevő-import: kétlépéses jóváhagyás, szerepkör és jelenlét."""
import datetime
import importlib
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    MeetingParticipantAttendanceMode,
    MeetingParticipantPresence,
    MeetingParticipantRole,
    event_attendance_model,
    event_invitation_model,
    event_rsvp_model,
    group_calendar_event_model,
    group_calendar_model,
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
    user_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
modify_minutes_module = importlib.import_module("services.minutes.utils.modify.minutes")
create_participant_module = importlib.import_module("services.minutes.utils.create.participant")
modify_participant_module = importlib.import_module("services.minutes.utils.modify.participant")
create_agenda_module = importlib.import_module("services.minutes.utils.create.agenda_item")
list_module = importlib.import_module("services.minutes.utils.get.list")
calendar_candidates_module = importlib.import_module("services.minutes.utils.get.calendar_candidates")
calendar_link_module = importlib.import_module("services.minutes.utils.calendar_link")

IP = "127.0.0.1"
Participant = meeting_participant_model.MeetingParticipant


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
            meeting_agenda_item_model.MeetingAgendaItem.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
            GroupMembers.__table__,
            GroupRoles.__table__,
            group_calendar_model.GroupCalendar.__table__,
            group_calendar_event_model.GroupCalendarEvent.__table__,
            event_invitation_model.EventInvitation.__table__,
            event_rsvp_model.EventRsvp.__table__,
            event_attendance_model.EventAttendance.__table__,
            user_model.User.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in (
        minutes_module, create_minutes_module, modify_minutes_module, create_participant_module,
        modify_participant_module, create_agenda_module, list_module, calendar_candidates_module,
        calendar_link_module,
    ):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _make_minutes(service, group_id, calendar_event_id=None, minute_taker_id=None):
    return service.create(
        ip=IP, group_id=group_id, subject="Előtöltés teszt",
        meeting_date=datetime.datetime.now(datetime.timezone.utc), actor_user_id=uuid.uuid4(),
        minute_taker_id=minute_taker_id or uuid.uuid4(), calendar_event_id=calendar_event_id,
    )


def _make_event(session_factory, group_id):
    with session_factory() as session:
        with session.begin():
            calendar = group_calendar_model.GroupCalendar(group_id=group_id, calendar_name="Naptár")
            session.add(calendar)
            session.flush()
            event = group_calendar_event_model.GroupCalendarEvent(calendar_id=calendar.id, name="Közgyűlés")
            session.add(event)
            session.flush()
            return event.id


def _add_user(session_factory, user_id, username):
    with session_factory() as session:
        with session.begin():
            session.add(user_model.User(
                id=user_id, username=username, email=f"{username}@example.com",
                full_name=username, password="x", is_active=True,
            ))


def _add_member(session_factory, group_id, user_id, role_name):
    with session_factory() as session:
        with session.begin():
            role = GroupRoles(group_id=group_id, name=role_name)
            session.add(role)
            session.flush()
            session.add(GroupMembers(group_id=group_id, user_id=user_id, group_role_id=role.id))
            return role.id


def _mark_attendance(session_factory, event_id, user_id, attended, note=None):
    with session_factory() as session:
        with session.begin():
            session.add(event_attendance_model.EventAttendance(
                event_id=event_id, user_id=user_id, attended=attended,
                source="MANUAL", marked_by_user_id=uuid.uuid4(), note=note,
            ))


def _participants(session_factory, minutes_id):
    with session_factory() as session:
        rows = session.query(Participant).filter(Participant.minutes_id == minutes_id).all()
        session.expunge_all()
        return {row.user_id: row for row in rows}


# ----------------------------------------------------------------------
# Esemény ↔ jegyzőkönyv kötés
# ----------------------------------------------------------------------

def test_create_rejects_event_of_another_group(service, session_factory):
    other_group_event = _make_event(session_factory, uuid.uuid4())

    with pytest.raises(HTTPException) as exc_info:
        _make_minutes(service, uuid.uuid4(), calendar_event_id=other_group_event)
    assert exc_info.value.status_code == 404


def test_modify_links_own_event_and_list_filters_by_it(service, session_factory):
    group_id = uuid.uuid4()
    event_id = _make_event(session_factory, group_id)
    linked_minutes = _make_minutes(service, group_id)
    _make_minutes(service, group_id)

    service.modify(
        ip=IP, minutes_id=linked_minutes, group_id=group_id, actor_user_id=uuid.uuid4(),
        calendar_event_id=event_id,
    )

    result = service.list_minutes(ip=IP, group_id=group_id, calendar_event_id=event_id)
    assert [item.id for item in result["minutes"]] == [linked_minutes]


def test_modify_rejects_event_of_another_group(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    other_group_event = _make_event(session_factory, uuid.uuid4())

    with pytest.raises(HTTPException):
        service.modify(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
            calendar_event_id=other_group_event,
        )


# ----------------------------------------------------------------------
# Jelölt-lista
# ----------------------------------------------------------------------

def test_candidates_lists_invitees_rsvps_and_attendees_without_writing_participants(service, session_factory):
    group_id = uuid.uuid4()
    event_id = _make_event(session_factory, group_id)
    minutes_id = _make_minutes(service, group_id, calendar_event_id=event_id)
    invited_user, rsvp_user, attended_user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _add_user(session_factory, invited_user, "meghivott")
    _add_user(session_factory, rsvp_user, "rsvp")
    _add_user(session_factory, attended_user, "jelenlevo")
    _add_member(session_factory, group_id, attended_user, "Elnök")

    with session_factory() as session:
        with session.begin():
            session.add(event_invitation_model.EventInvitation(
                event_id=event_id, invited_user_id=invited_user, invited_by_user_id=uuid.uuid4(),
                status="PENDING",
            ))
            session.add(event_rsvp_model.EventRsvp(
                event_id=event_id, user_id=rsvp_user, status="MAYBE",
                responded_at=datetime.datetime.now(datetime.timezone.utc),
            ))
    _mark_attendance(session_factory, event_id, attended_user, True, note="10:30-tól")

    # calendar_event_id nélkül: a jegyzőkönyvhöz kötött eseményt használja.
    candidates = service.get_calendar_attendance_candidates(ip=IP, minutes_id=minutes_id, group_id=group_id)
    by_user = {c.user_id: c for c in candidates}
    assert set(by_user) == {invited_user, rsvp_user, attended_user}
    assert by_user[invited_user].invitation_status == "PENDING"
    assert by_user[invited_user].username == "meghivott"
    assert by_user[invited_user].suggested_presence is None
    assert by_user[rsvp_user].rsvp_status == "MAYBE"
    assert by_user[attended_user].attended is True
    assert by_user[attended_user].attendance_note == "10:30-tól"
    assert by_user[attended_user].group_role_name == "Elnök"
    assert by_user[attended_user].suggested_presence == MeetingParticipantPresence.FULL
    assert all(c.already_participant is False for c in candidates)
    assert _participants(session_factory, minutes_id) == {}


def test_candidates_flags_already_added_participants(service, session_factory):
    group_id = uuid.uuid4()
    event_id = _make_event(session_factory, group_id)
    minutes_id = _make_minutes(service, group_id)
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


def test_candidates_reject_event_of_another_group(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    other_group_event = _make_event(session_factory, uuid.uuid4())
    _mark_attendance(session_factory, other_group_event, uuid.uuid4(), True)

    with pytest.raises(HTTPException) as exc_info:
        service.get_calendar_attendance_candidates(
            ip=IP, minutes_id=minutes_id, group_id=group_id, event_id=other_group_event)
    assert exc_info.value.status_code == 404


def test_candidates_require_an_event(service):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)

    with pytest.raises(HTTPException) as exc_info:
        service.get_calendar_attendance_candidates(ip=IP, minutes_id=minutes_id, group_id=group_id)
    assert exc_info.value.status_code == 422 or exc_info.value.status_code == 400


# ----------------------------------------------------------------------
# Felvétel szerepkörrel és jelenléttel
# ----------------------------------------------------------------------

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

    participants = _participants(session_factory, minutes_id)
    assert set(participants) == {selected_user}
    assert not_selected_user not in participants
    assert participants[selected_user].role == MeetingParticipantRole.ATTENDEE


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
    assert len(_participants(session_factory, minutes_id)) == 1


def test_confirm_sets_role_presence_and_group_role_snapshot(service, session_factory):
    group_id = uuid.uuid4()
    event_id = _make_event(session_factory, group_id)
    minutes_id = _make_minutes(service, group_id, calendar_event_id=event_id)
    chair, late_online, absent, unmarked = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    chair_role_id = _add_member(session_factory, group_id, chair, "Elnök")
    _add_member(session_factory, group_id, late_online, "Tag")
    _mark_attendance(session_factory, event_id, chair, True)
    _mark_attendance(session_factory, event_id, absent, False)
    _mark_attendance(session_factory, event_id, late_online, True)

    created = service.confirm_participants_from_event(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        selections=[
            minutes_module.EventParticipantSelection(user_id=chair, role="CHAIR", attendance_mode="IN_PERSON"),
            minutes_module.EventParticipantSelection(
                user_id=late_online, presence="PARTIAL", attendance_mode="ONLINE", presence_note=" 10:30-tól "),
            minutes_module.EventParticipantSelection(user_id=absent, attendance_mode="ONLINE"),
        ],
        selected_user_ids=[unmarked, chair],
    )
    assert len(created) == 4

    participants = _participants(session_factory, minutes_id)
    assert participants[chair].role == MeetingParticipantRole.CHAIR
    assert participants[chair].presence == MeetingParticipantPresence.FULL  # a naptárból előtöltve
    assert participants[chair].attendance_mode == MeetingParticipantAttendanceMode.IN_PERSON
    assert participants[chair].group_role_name == "Elnök"

    assert participants[late_online].role == MeetingParticipantRole.ATTENDEE
    assert participants[late_online].presence == MeetingParticipantPresence.PARTIAL  # megadott > naptár
    assert participants[late_online].attendance_mode == MeetingParticipantAttendanceMode.ONLINE
    assert participants[late_online].presence_note == "10:30-tól"
    assert participants[late_online].group_role_name == "Tag"

    assert participants[absent].presence == MeetingParticipantPresence.ABSENT
    assert participants[absent].attendance_mode is None  # távol lévőnek nincs módja
    assert participants[absent].group_role_name is None  # nem csoporttag

    assert participants[unmarked].presence is None
    assert participants[unmarked].role == MeetingParticipantRole.ATTENDEE

    # A szerepkör átnevezése nem írja át utólag a jegyzőkönyvet (snapshot).
    with session_factory() as session:
        with session.begin():
            session.get(GroupRoles, chair_role_id).name = "Volt elnök"
    assert _participants(session_factory, minutes_id)[chair].group_role_name == "Elnök"


def test_confirm_validates_everyone_before_adding_anyone(service, session_factory, monkeypatch):
    group_id = uuid.uuid4()
    minute_taker = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id, minute_taker_id=minute_taker)
    ok_user = uuid.uuid4()

    with pytest.raises(HTTPException):
        service.confirm_participants_from_event(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
            selections=[
                minutes_module.EventParticipantSelection(user_id=ok_user),
                # A jegyzőkönyvvezető nem lehet egyben hitelesítő.
                minutes_module.EventParticipantSelection(user_id=minute_taker, role="WITNESS"),
            ],
        )
    assert _participants(session_factory, minutes_id) == {}

    with pytest.raises(HTTPException):
        service.confirm_participants_from_event(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
            selections=[minutes_module.EventParticipantSelection(user_id=ok_user, presence="HALF")],
        )
    assert _participants(session_factory, minutes_id) == {}


# ----------------------------------------------------------------------
# Kézi felvétel / módosítás és verzióváltás
# ----------------------------------------------------------------------

def test_add_and_modify_participant_presence(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    user_id = uuid.uuid4()
    _add_member(session_factory, group_id, user_id, "Titkár")

    participant_id = service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="ATTENDEE", actor_user_id=uuid.uuid4(),
        user_id=user_id, presence="full", attendance_mode="in_person",
    )
    row = _participants(session_factory, minutes_id)[user_id]
    assert row.group_role_name == "Titkár"
    assert row.presence == MeetingParticipantPresence.FULL
    assert row.attendance_mode == MeetingParticipantAttendanceMode.IN_PERSON

    changes = service.modify_participant(
        ip=IP, participant_id=participant_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        presence="PARTIAL", presence_note="korábban távozott",
    )
    assert changes == ["presence", "presence_note"]
    row = _participants(session_factory, minutes_id)[user_id]
    assert row.presence == MeetingParticipantPresence.PARTIAL
    assert row.attendance_mode == MeetingParticipantAttendanceMode.IN_PERSON  # nem érkezett → nem változik

    changes = service.modify_participant(
        ip=IP, participant_id=participant_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        presence="ABSENT", presence_note="",
    )
    assert changes == ["presence", "attendance_mode", "presence_note"]
    row = _participants(session_factory, minutes_id)[user_id]
    assert row.presence == MeetingParticipantPresence.ABSENT
    assert row.attendance_mode is None
    assert row.presence_note is None

    service.modify_participant(
        ip=IP, participant_id=participant_id, group_id=group_id, actor_user_id=uuid.uuid4(), presence="",
    )
    assert _participants(session_factory, minutes_id)[user_id].presence is None


def test_revise_keeps_presence_and_original_group_role(service, session_factory, monkeypatch):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    user_id = uuid.uuid4()
    role_id = _add_member(session_factory, group_id, user_id, "Elnök")
    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="CHAIR", actor_user_id=uuid.uuid4(),
        user_id=user_id, presence="PARTIAL", attendance_mode="ONLINE", presence_note="11:00-ig",
    )
    with session_factory() as session:
        with session.begin():
            session.get(GroupRoles, role_id).name = "Tag"
            session.get(meeting_minutes_model.MeetingMinutes, minutes_id).status = (
                meeting_minutes_model.MeetingMinutesStatus.APPROVED)
    monkeypatch.setattr(minutes_module.MeetingMinutesServices, "_MeetingMinutesServices__archive_for_revision",
                        staticmethod(lambda *args, **kwargs: None))

    new_minutes_id = service.revise(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    row = _participants(session_factory, new_minutes_id)[user_id]
    assert row.role == MeetingParticipantRole.CHAIR
    assert row.presence == MeetingParticipantPresence.PARTIAL
    assert row.attendance_mode == MeetingParticipantAttendanceMode.ONLINE
    assert row.presence_note == "11:00-ig"
    assert row.group_role_name == "Elnök"
