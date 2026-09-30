"""Esemeny RSVP, jelenlet-igazolas es felkeres domain szolgaltatasok unit tesztjei."""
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
from models import (  # noqa: E402
    event_attendance_audit_model,
    event_attendance_model,
    event_invitation_model,
    event_rsvp_model,
    group_calendar_event_model,
    group_calendar_model,
    group_members_models,
    groups_model,
    user_model,
)
from schemas.IN import (  # noqa: E402
    CreateEventInvitation,
    GetEventAttendance,
    GetEventInvitation,
    GetEventParticipants,
    GetEventRsvp,
    MarkEventAttendance,
    RespondEventInvitation,
    SetEventRsvp,
)
from services.group.utils.get.group_id import GroupID  # noqa: E402
from services.user.utils.get.user_id_corver import UserID  # noqa: E402

group_module = importlib.import_module("services.group.group")
event_rsvp_service = importlib.import_module("services.group.utils.create.event_rsvp")
event_attendance_service = importlib.import_module("services.group.utils.create.event_attendance")
event_invitation_create_service = importlib.import_module("services.group.utils.create.event_invitation")
event_invitation_modify_service = importlib.import_module("services.group.utils.modify.event_invitation")

IP = "127.0.0.1"

TABLES = [
    groups_model.Groups.__table__,
    user_model.User.__table__,
    group_members_models.GroupMembers.__table__,
    group_calendar_model.GroupCalendar.__table__,
    group_calendar_event_model.GroupCalendarEvent.__table__,
    event_rsvp_model.EventRsvp.__table__,
    event_attendance_model.EventAttendance.__table__,
    event_attendance_audit_model.EventAttendanceAudit.__table__,
    event_invitation_model.EventInvitation.__table__,
]


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=TABLES)
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _patch_session_local(monkeypatch, session_factory):
    monkeypatch.setattr(group_module, "SessionLocal", session_factory)
    monkeypatch.setattr(event_rsvp_service, "SessionLocal", session_factory)
    monkeypatch.setattr(event_attendance_service, "SessionLocal", session_factory)
    monkeypatch.setattr(event_invitation_create_service, "SessionLocal", session_factory)
    monkeypatch.setattr(event_invitation_modify_service, "SessionLocal", session_factory)


@pytest.fixture(autouse=True)
def _patch_user_full_name(monkeypatch):
    # A valodi GetUserFullName a globalis (Postgres) SessionLocal-t hasznalja.
    monkeypatch.setattr(group_module, "GetUserFullName", lambda ip, user_id: f"user-{user_id}")


@pytest.fixture(autouse=True)
def _no_real_notifications(monkeypatch):
    # A meghíváskor küldött értesítés a globális (Postgres) SessionLocal-t és a valódi csatornákat használná.
    sent = []

    class _FakeNotifiers:
        def __init__(self, ip, *, types, message_obj, access_token=None):
            sent.append(message_obj)

        async def __call__(self):
            return None

    monkeypatch.setattr(group_module, "Notifiers", _FakeNotifiers)
    monkeypatch.setattr(group_module, "GetGroupName", lambda ip, group_id: "Teszt csoport")
    return sent


@pytest.fixture(autouse=True)
def _patch_access_token_user_id(monkeypatch):
    # A Bearer mezobe a tesztek kozvetlenul a hivo user_id string alakjat teszik,
    # a valodi JWT-dekodolas helyett igy egy egyszeru UUID-parse-ra cserelheto.
    monkeypatch.setattr(
        group_module, "AccessTokenUserID",
        lambda ip, access_token: uuid.UUID(access_token),
    )


def _create_group_and_calendar(session_factory):
    group_id = uuid.uuid4()
    calendar_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(groups_model.Groups(id=group_id, name="Teszt csoport", description="teszt"))
            session.add(group_calendar_model.GroupCalendar(
                id=calendar_id, group_id=group_id, calendar_name="Teszt naptar",
            ))
    return group_id, calendar_id


def _create_user(session_factory, group_id):
    user_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(user_model.User(
                id=user_id, username=f"user-{user_id}", email=f"{user_id}@test.local", password="x",
            ))
            session.add(group_members_models.GroupMembers(group_id=group_id, user_id=user_id))
    return user_id


def _create_event(session_factory, calendar_id, *, kind="SINGLE", **overrides):
    event_id = uuid.uuid4()
    # Jövőbeli esemény: a már elkezdődött eseményre adott meghívás-válasz elutasított (ld. response_window).
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    fields = {
        "id": event_id,
        "calendar_id": calendar_id,
        "kind": kind,
        "name": "Teszt esemeny",
        "start_at": now,
        "end_at": now + datetime.timedelta(hours=1),
    }
    if kind == "SERIES":
        fields["rrule"] = "FREQ=WEEKLY"
    fields.update(overrides)
    with session_factory() as session:
        with session.begin():
            session.add(group_calendar_event_model.GroupCalendarEvent(**fields))
    return event_id


@pytest.fixture()
def world(session_factory):
    group_id, calendar_id = _create_group_and_calendar(session_factory)
    event_id = _create_event(session_factory, calendar_id)
    user_a = _create_user(session_factory, group_id)
    user_b = _create_user(session_factory, group_id)
    return {
        "group_id": group_id,
        "calendar_id": calendar_id,
        "event_id": event_id,
        "user_a": user_a,
        "user_b": user_b,
    }


def _bearer(user_id: uuid.UUID) -> str:
    return str(user_id)


def _rsvp_input(world, user_id, status="GOING"):
    return SetEventRsvp(
        Bearer=_bearer(user_id),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        status=status,
    )


def test_set_event_rsvp_insert_then_update(world):
    service = group_module.Group()

    service.seteventrsvp(ip=IP, group=_rsvp_input(world, world["user_a"], "MAYBE"))
    service.seteventrsvp(ip=IP, group=_rsvp_input(world, world["user_a"], "GOING"))

    rows = service.geteventrsvp(ip=IP, group=GetEventRsvp(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    assert len(rows) == 1
    assert rows[0]["status"] == "GOING"
    assert rows[0]["modified_at"] is not None


def test_set_event_rsvp_independent_per_user(world):
    service = group_module.Group()

    service.seteventrsvp(ip=IP, group=_rsvp_input(world, world["user_a"], "GOING"))
    service.seteventrsvp(ip=IP, group=_rsvp_input(world, world["user_b"], "NOT_GOING"))

    rows = service.geteventrsvp(ip=IP, group=GetEventRsvp(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    statuses = {str(UserID().decode(row["user_id"])): row["status"] for row in rows}
    assert statuses[str(world["user_a"])] == "GOING"
    assert statuses[str(world["user_b"])] == "NOT_GOING"


def test_set_event_rsvp_rejects_series_event(session_factory, world):
    series_event_id = _create_event(session_factory, world["calendar_id"], kind="SERIES")
    service = group_module.Group()

    with pytest.raises(HTTPException) as exc:
        service.seteventrsvp(ip=IP, group=SetEventRsvp(
            Bearer=_bearer(world["user_a"]),
            group_id=GroupID().encode(world["group_id"]),
            group_calendar_event_id=str(series_event_id),
            status="GOING",
        ))
    assert exc.value.status_code == 409


def test_mark_event_attendance_tracks_audit_history(world):
    service = group_module.Group()
    leader = world["user_a"]
    subject = world["user_b"]

    service.markeventattendance(ip=IP, group=MarkEventAttendance(
        Bearer=_bearer(leader),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        user_id=UserID().encode(subject),
        attended=True,
    ))
    service.markeventattendance(ip=IP, group=MarkEventAttendance(
        Bearer=_bearer(leader),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        user_id=UserID().encode(subject),
        attended=False,
        note="tevedes volt",
    ))

    rows = service.geteventattendance(ip=IP, group=GetEventAttendance(
        Bearer=_bearer(leader),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    assert len(rows) == 1
    assert rows[0]["attended"] is False
    assert rows[0]["note"] == "tevedes volt"

    with group_module.SessionLocal() as session:
        audit_rows = (
            session.query(event_attendance_audit_model.EventAttendanceAudit)
            .order_by(event_attendance_audit_model.EventAttendanceAudit.changed_at)
            .all()
        )
    assert len(audit_rows) == 2
    assert audit_rows[0].previous_attended is None
    assert audit_rows[0].new_attended is True
    assert audit_rows[1].previous_attended is True
    assert audit_rows[1].new_attended is False


def test_create_event_invitation_rejects_duplicate_pending(world):
    service = group_module.Group()
    invitation_input = CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    )
    service.createeventinvitation(ip=IP, group=invitation_input)

    with pytest.raises(HTTPException) as exc:
        service.createeventinvitation(ip=IP, group=invitation_input)
    assert exc.value.status_code == 409


def test_respond_event_invitation_accepted_creates_going_rsvp(world):
    service = group_module.Group()
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    ))

    service.respondeventinvitation(ip=IP, group=RespondEventInvitation(
        Bearer=_bearer(world["user_b"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        status="ACCEPTED",
    ))

    rsvp_rows = service.geteventrsvp(ip=IP, group=GetEventRsvp(
        Bearer=_bearer(world["user_b"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    assert len(rsvp_rows) == 1
    assert rsvp_rows[0]["status"] == "GOING"
    assert UserID().decode(rsvp_rows[0]["user_id"]) == world["user_b"]


def test_respond_event_invitation_declined_sets_not_going_rsvp(world):
    service = group_module.Group()
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    ))

    service.respondeventinvitation(ip=IP, group=RespondEventInvitation(
        Bearer=_bearer(world["user_b"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        status="DECLINED",
    ))

    rsvp_rows = service.geteventrsvp(ip=IP, group=GetEventRsvp(
        Bearer=_bearer(world["user_b"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    assert len(rsvp_rows) == 1
    assert rsvp_rows[0]["status"] == "NOT_GOING"

    invitation_rows = service.geteventinvitation(ip=IP, group=GetEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))
    assert invitation_rows[0]["status"] == "DECLINED"


def test_reinvite_after_decline_resets_to_pending(world):
    service = group_module.Group()
    kwargs = dict(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    )
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(**kwargs))
    service.respondeventinvitation(ip=IP, group=RespondEventInvitation(
        Bearer=_bearer(world["user_b"]),
        group_id=kwargs["group_id"],
        group_calendar_event_id=kwargs["group_calendar_event_id"],
        status="DECLINED",
    ))

    service.createeventinvitation(ip=IP, group=CreateEventInvitation(**kwargs))

    rows = service.geteventinvitation(ip=IP, group=GetEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=kwargs["group_id"],
        group_calendar_event_id=kwargs["group_calendar_event_id"],
    ))
    assert len(rows) == 1
    assert rows[0]["status"] == "PENDING"


def test_respond_event_invitation_twice_raises(world):
    service = group_module.Group()
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    ))
    respond = RespondEventInvitation(
        Bearer=_bearer(world["user_b"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        status="DECLINED",
    )
    service.respondeventinvitation(ip=IP, group=respond)

    with pytest.raises(HTTPException) as exc:
        service.respondeventinvitation(ip=IP, group=respond)
    assert exc.value.status_code == 409


def test_respond_event_invitation_without_invite_raises(world):
    service = group_module.Group()

    with pytest.raises(HTTPException) as exc:
        service.respondeventinvitation(ip=IP, group=RespondEventInvitation(
            Bearer=_bearer(world["user_b"]),
            group_id=GroupID().encode(world["group_id"]),
            group_calendar_event_id=str(world["event_id"]),
            status="ACCEPTED",
        ))
    assert exc.value.status_code == 404


def test_mark_event_attendance_rejects_non_member(world):
    service = group_module.Group()
    outsider = uuid.uuid4()

    with pytest.raises(HTTPException) as exc:
        service.markeventattendance(ip=IP, group=MarkEventAttendance(
            Bearer=_bearer(world["user_a"]),
            group_id=GroupID().encode(world["group_id"]),
            group_calendar_event_id=str(world["event_id"]),
            user_id=UserID().encode(outsider),
            attended=True,
        ))
    assert exc.value.status_code == 404


def _participants(service, world, viewer):
    return service.geteventparticipants(ip=IP, group=GetEventParticipants(
        Bearer=_bearer(world[viewer]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
    ))


def test_participants_merge_one_row_per_user_with_is_me(world, monkeypatch):
    service = group_module.Group()
    monkeypatch.setattr(service, "_caller_has_group_permission", lambda *a, **k: True)
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    ))

    rows = _participants(service, world, "user_b")

    assert len(rows) == 1
    assert rows[0]["is_me"] is True
    assert rows[0]["invitation_status"] == "PENDING"
    assert rows[0]["rsvp_status"] is None
    assert rows[0]["attended"] is None


def test_participants_hide_others_invitation_without_invite_permission(world, monkeypatch):
    service = group_module.Group()
    monkeypatch.setattr(service, "_caller_has_group_permission", lambda *a, **k: False)
    service.createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=_bearer(world["user_a"]),
        group_id=GroupID().encode(world["group_id"]),
        group_calendar_event_id=str(world["event_id"]),
        invited_user_id=UserID().encode(world["user_b"]),
    ))

    # user_a nem lathatja mas meghivasat jog nelkul (es sajat meghivasa nincs)
    assert _participants(service, world, "user_a") == []
    assert _participants(service, world, "user_b")[0]["invitation_status"] == "PENDING"
