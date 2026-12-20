"""Jegyzőkönyv címkézés, archiválás, soft delete (kuka), 30 napos visszaállítás és takarítás unit tesztjei."""
import datetime
import importlib
import re
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from core import config, logger  # noqa: E402
from db.base import Base  # noqa: E402
from models import (  # noqa: E402
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)
from models.files.files import Files  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402

minutes_module = importlib.import_module("services.minutes.minutes")

# Minden modul, ami a `SessionLocal`-t közvetlenül használja (a teszt sqlite-ra irányítja).
_SESSION_MODULES = tuple(importlib.import_module(name) for name in (
    "services.minutes.minutes",
    "services.minutes.utils.create.minutes",
    "services.minutes.utils.create.agenda_item",
    "services.minutes.utils.create.participant",
    "services.minutes.utils.create.attachment",
    "services.minutes.utils.delete.minutes",
    "services.minutes.utils.delete.purge",
    "services.minutes.utils.get.all",
    "services.minutes.utils.get.list",
    "services.minutes.utils.get.tags",
    "services.minutes.utils.get.trash",
    "services.minutes.utils.get.versions",
    "services.minutes.utils.modify.agenda_item",
    "services.minutes.utils.modify.archive",
    "services.minutes.utils.modify.minutes",
    "services.minutes.utils.modify.tags",
    "services.minutes.utils.modify.trash_restore",
))
get_all_module = importlib.import_module("services.minutes.utils.get.all")
purge_module = importlib.import_module("services.minutes.utils.delete.purge")

IP = "127.0.0.1"
Status = meeting_minutes_model.MeetingMinutesStatus
Action = meeting_minutes_history_model.MeetingMinutesHistoryActionType


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine,
        tables=[
            meeting_minutes_model.MeetingMinutes.__table__,
            MeetingMinutesTag.__table__,
            meeting_minutes_history_model.MeetingMinutesHistory.__table__,
            meeting_agenda_item_model.MeetingAgendaItem.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
            Files.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def audit_log(monkeypatch):
    """A `minutes.log` sorai (típus, üzenet) - nem írunk a valódi /var/log/worf alá."""
    lines: list[tuple[str, str]] = []
    monkeypatch.setattr(logger, "minutes", lambda ip, extra, msg: lines.append((extra["types"], f"{msg} {extra}")))
    return lines


@pytest.fixture(autouse=True)
def _no_real_notifications():
    with (
        patch.object(minutes_module, "Notifiers") as mock_notifiers_cls,
        patch.object(minutes_module, "GetGroupName", return_value="Teszt csoport"),
    ):
        mock_notifiers_cls.return_value = AsyncMock()
        yield


@pytest.fixture()
def service(monkeypatch, session_factory, audit_log):
    for module in _SESSION_MODULES:
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    monkeypatch.setattr(get_all_module, "GetUserFullName", lambda **_: None)
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create(service, group_id, subject="Havi gyűlés"):
    return service.create(
        ip=IP, group_id=group_id, subject=subject, meeting_date=_now(),
        actor_user_id=uuid.uuid4(), minute_taker_id=uuid.uuid4())


def _set(session_factory, minutes_id, **fields):
    with session_factory() as session:
        with session.begin():
            row = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
            for name, value in fields.items():
                setattr(row, name, value)


def _row(session_factory, minutes_id):
    with session_factory() as session:
        row = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
        session.expunge_all()
        return row


def _history(session_factory, group_id, action):
    with session_factory() as session:
        return session.query(meeting_minutes_history_model.MeetingMinutesHistory).filter(
            meeting_minutes_history_model.MeetingMinutesHistory.group_id == group_id,
            meeting_minutes_history_model.MeetingMinutesHistory.action_type == action,
        ).all()


def _status_code(exc_info) -> int | None:
    return getattr(exc_info.value, "status_code", None)


def _detail(exc_info):
    return getattr(exc_info.value, "detail", None)


def _listed_ids(service, group_id, **kwargs):
    return {item.id for item in service.list_minutes(ip=IP, group_id=group_id, **kwargs)["minutes"]}


# ----------------------------------------------------------------------
# Címkék
# ----------------------------------------------------------------------

def test_add_tags_normalizes_and_dedupes_case_insensitively(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    actor = uuid.uuid4()

    tags = service.add_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor,
        tags=["  Pénzügy ", "pénzügy", "Éves   terv"])
    # a sorrend `casefold` szerinti (kódpont-alapú), a DB-collationtől független
    assert tags == ["Pénzügy", "Éves terv"]

    # Idempotens: ugyanaz újra nem duplikál, és nem ír új history-sort.
    again = service.add_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, tags=["PÉNZÜGY"])
    assert again == ["Pénzügy", "Éves terv"]


def test_add_tags_records_history(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    service.add_tags(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=["egy"])

    changed = _history(session_factory, group_id, Action.FIELD_CHANGED)
    assert len(changed) == 1
    assert changed[0].old_value == "tags="
    assert changed[0].new_value == "tags=egy"


def test_add_tags_rejects_more_than_the_limit(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    service.add_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(),
        tags=[f"címke{i}" for i in range(10)])

    with pytest.raises(Exception) as exc_info:
        service.add_tags(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=["tizenegyedik"])
    assert _status_code(exc_info) == 422
    assert _detail(exc_info) == "minutes.tag_limit_reached"


@pytest.mark.parametrize("bad_tag", ["", "   ", "x" * 51, "sor\x00törés"])
def test_add_tags_rejects_invalid_names(service, bad_tag):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.add_tags(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=[bad_tag])
    assert _status_code(exc_info) == 422
    assert _detail(exc_info) == "minutes.tag_invalid"


def test_remove_tags_is_idempotent(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    actor = uuid.uuid4()
    service.add_tags(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, tags=["a", "b"])

    assert service.remove_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, tags=["A", "nincs ilyen"]) == ["b"]
    assert service.remove_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, tags=["a"]) == ["b"]


def test_tags_from_another_group_are_not_reachable(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.add_tags(
            ip=IP, minutes_id=minutes_id, group_id=uuid.uuid4(), actor_user_id=uuid.uuid4(), tags=["x"])
    assert _status_code(exc_info) == 404


def test_tags_are_returned_by_get_list_and_filter_case_insensitively(service):
    group_id = uuid.uuid4()
    tagged_id = _create(service, group_id, subject="Címkézett")
    plain_id = _create(service, group_id, subject="Címke nélkül")
    service.add_tags(
        ip=IP, minutes_id=tagged_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=["Pénzügy", "2026"])

    assert service.get(ip=IP, minutes_id=tagged_id, group_id=group_id).tags == ["2026", "Pénzügy"]
    assert service.get(ip=IP, minutes_id=plain_id, group_id=group_id).tags == []

    listed = service.list_minutes(ip=IP, group_id=group_id)["minutes"]
    assert {item.id: item.tags for item in listed} == {tagged_id: ["2026", "Pénzügy"], plain_id: []}

    filtered = service.list_minutes(ip=IP, group_id=group_id, tag="  PÉNZÜGY ")
    assert [item.id for item in filtered["minutes"]] == [tagged_id]
    assert filtered["total_minutes"] == 1


def test_list_tags_counts_only_live_minutes(service, session_factory):
    group_id = uuid.uuid4()
    first, second = _create(service, group_id), _create(service, group_id)
    actor = uuid.uuid4()
    service.add_tags(ip=IP, minutes_id=first, group_id=group_id, actor_user_id=actor, tags=["Közös", "Csak első"])
    service.add_tags(ip=IP, minutes_id=second, group_id=group_id, actor_user_id=actor, tags=["közös"])

    assert service.list_tags(ip=IP, group_id=group_id) == [
        {"name": "Csak első", "count": 1}, {"name": "Közös", "count": 2}]

    service.delete(ip=IP, minutes_id=second, group_id=group_id, actor_user_id=actor)
    assert service.list_tags(ip=IP, group_id=group_id) == [
        {"name": "Csak első", "count": 1}, {"name": "Közös", "count": 1}]
    assert service.list_tags(ip=IP, group_id=uuid.uuid4()) == []


def test_revise_carries_tags_over_to_the_new_version(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    service.add_tags(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=["Éves", "Terv"])
    _set(session_factory, minutes_id, status=Status.APPROVED)

    new_id = service.revise(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert service.get(ip=IP, minutes_id=new_id, group_id=group_id).tags == ["Terv", "Éves"]


# ----------------------------------------------------------------------
# Archiválás
# ----------------------------------------------------------------------

def test_archive_hides_from_default_list_and_can_be_filtered(service, session_factory, audit_log):
    group_id = uuid.uuid4()
    active_id, archived_id = _create(service, group_id, "Aktív"), _create(service, group_id, "Archivált")
    actor = uuid.uuid4()

    assert service.archive(ip=IP, minutes_id=archived_id, group_id=group_id, actor_user_id=actor) is True

    assert _listed_ids(service, group_id) == {active_id}
    assert _listed_ids(service, group_id, archived=True) == {archived_id}
    assert _listed_ids(service, group_id, archived=None) == {active_id, archived_id}

    row = _row(session_factory, archived_id)
    assert row.archived_at is not None and row.archived_by_id == actor
    assert len(_history(session_factory, group_id, Action.ARCHIVED)) == 1
    assert [types for types, _ in audit_log] == ["ARCHIVE"]
    assert str(archived_id) in audit_log[0][1] and str(actor) not in audit_log[0][1]

    # Az archivált jegyzőkönyv továbbra is olvasható.
    assert service.get(ip=IP, minutes_id=archived_id, group_id=group_id).archived_at is not None


def test_unarchive_restores_visibility_and_editing(service, session_factory, audit_log):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    actor = uuid.uuid4()
    service.archive(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor)

    # Archiváltan írásvédett.
    with pytest.raises(Exception) as exc_info:
        service.modify(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, subject="Új")
    assert _status_code(exc_info) == 422
    assert _detail(exc_info) == "minutes.archived_read_only"

    assert service.unarchive(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor) is True
    assert _listed_ids(service, group_id) == {minutes_id}
    service.modify(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, subject="Új tárgy")
    assert _row(session_factory, minutes_id).subject == "Új tárgy"
    assert [types for types, _ in audit_log] == ["ARCHIVE", "UNARCHIVE"]
    assert len(_history(session_factory, group_id, Action.UNARCHIVED)) == 1


def test_archive_state_rules(service, session_factory):
    group_id = uuid.uuid4()
    pending_id = _create(service, group_id)
    minutes_id = _create(service, group_id)
    _set(session_factory, pending_id, status=Status.PENDING_APPROVAL)

    with pytest.raises(Exception) as exc_info:
        service.archive(ip=IP, minutes_id=pending_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.archive_invalid_state")

    service.archive(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    with pytest.raises(Exception) as exc_info:
        service.archive(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.archive_invalid_state")

    fresh_id = _create(service, group_id)
    with pytest.raises(Exception) as exc_info:
        service.unarchive(ip=IP, minutes_id=fresh_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.not_archived")


def test_archived_minutes_cannot_be_revised_or_finalized(service, session_factory):
    group_id = uuid.uuid4()
    approved_id = _create(service, group_id, "Jóváhagyott")
    draft_id = _create(service, group_id, "Piszkozat")
    _set(session_factory, approved_id, status=Status.APPROVED)
    actor = uuid.uuid4()
    service.archive(ip=IP, minutes_id=approved_id, group_id=group_id, actor_user_id=actor)
    service.archive(ip=IP, minutes_id=draft_id, group_id=group_id, actor_user_id=actor)

    for call in (
        lambda: service.revise(ip=IP, minutes_id=approved_id, group_id=group_id, actor_user_id=actor),
        lambda: service.finalize(ip=IP, minutes_id=draft_id, group_id=group_id, actor_user_id=actor),
    ):
        with pytest.raises(Exception) as exc_info:
            call()
        assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.archived_read_only")


def test_archive_of_another_group_is_404(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.archive(ip=IP, minutes_id=minutes_id, group_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    assert _status_code(exc_info) == 404


# ----------------------------------------------------------------------
# Törlés (kuka) és visszaállítás
# ----------------------------------------------------------------------

def test_delete_is_logged_with_who_what_and_status(service, audit_log):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id, subject="Törlendő\ngyűlés")
    actor = uuid.uuid4()

    service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor)

    assert len(audit_log) == 1
    types, message = audit_log[0]
    assert types == "DELETE"
    assert str(minutes_id) in message
    assert str(group_id) in message
    assert str(actor) not in message  # a user_id csak titkosítva kerül a logba
    assert "actor_user_id" in message
    assert "status=DRAFT" in message
    # Log-hamisítás ellen: a tárgy sortörése escape-elve kerül a naplóba.
    assert "Törlendő\\ngyűlés" in message and "\n" not in message


def test_failed_delete_is_not_logged(service, audit_log, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    _set(session_factory, minutes_id, status=Status.PENDING_APPROVAL)

    with pytest.raises(Exception) as exc_info:
        service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.delete_invalid_state")
    assert audit_log == []


def test_deleted_minutes_disappear_from_live_reads(service):
    group_id = uuid.uuid4()
    kept_id, deleted_id = _create(service, group_id, "Marad"), _create(service, group_id, "Törölt")
    service.delete(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4())

    assert _listed_ids(service, group_id) == {kept_id}
    assert _listed_ids(service, group_id, archived=None) == {kept_id}
    for call in (
        lambda: service.get(ip=IP, minutes_id=deleted_id, group_id=group_id),
        lambda: service.list_versions(ip=IP, minutes_id=deleted_id, group_id=group_id),
        lambda: service.modify(
            ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4(), subject="x"),
        lambda: service.delete(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4()),
        lambda: service.archive(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4()),
        lambda: service.add_tags(
            ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4(), tags=["x"]),
    ):
        with pytest.raises(Exception) as exc_info:
            call()
        assert _status_code(exc_info) == 404


def test_trash_list_shows_deleted_with_restore_deadline(service, session_factory):
    group_id = uuid.uuid4()
    deleted_id = _create(service, group_id, "Törölt")
    _create(service, group_id, "Élő")
    other_group_minutes = _create(service, uuid.uuid4(), "Másik csoport")
    actor = uuid.uuid4()
    service.add_tags(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=actor, tags=["régi"])
    service.delete(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=actor)
    service.delete(
        ip=IP, minutes_id=other_group_minutes, group_id=_row(session_factory, other_group_minutes).group_id,
        actor_user_id=actor)

    result = service.list_trash(ip=IP, group_id=group_id)
    assert result["total_minutes"] == 1
    item = result["minutes"][0]
    assert item["id"] == deleted_id
    assert item["deleted_by_id"] == actor
    assert item["tags"] == ["régi"]
    deleted_at = item["deleted_at"]
    if deleted_at.tzinfo is None:
        deleted_at = config.Timezone_OBJ.localize(deleted_at)
    assert item["restorable_until"] == deleted_at + datetime.timedelta(days=config.MINUTES_TRASH_RETENTION_DAYS)


def test_restore_deleted_brings_the_minutes_back(service, session_factory, audit_log):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id, "Visszaállítandó")
    actor = uuid.uuid4()
    service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor)

    assert service.restore_deleted(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor) is True

    row = _row(session_factory, minutes_id)
    assert row.deleted_at is None and row.deleted_by_id is None
    assert _listed_ids(service, group_id) == {minutes_id}
    assert service.list_trash(ip=IP, group_id=group_id)["total_minutes"] == 0
    assert len(_history(session_factory, group_id, Action.UNDELETED)) == 1
    assert [types for types, _ in audit_log] == ["DELETE", "RESTORE"]
    assert "subject='Visszaállítandó'" in audit_log[1][1]


def test_restore_deleted_within_the_window_but_not_after(service, session_factory):
    group_id = uuid.uuid4()
    inside_id, outside_id = _create(service, group_id, "Belül"), _create(service, group_id, "Kívül")
    actor = uuid.uuid4()
    for minutes_id in (inside_id, outside_id):
        service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor)
    retention = config.MINUTES_TRASH_RETENTION_DAYS
    _set(session_factory, inside_id, deleted_at=_now() - datetime.timedelta(days=retention - 1))
    _set(session_factory, outside_id, deleted_at=_now() - datetime.timedelta(days=retention + 1))

    assert service.restore_deleted(ip=IP, minutes_id=inside_id, group_id=group_id, actor_user_id=actor) is True

    with pytest.raises(Exception) as exc_info:
        service.restore_deleted(ip=IP, minutes_id=outside_id, group_id=group_id, actor_user_id=actor)
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.trash_restore_expired")
    assert _row(session_factory, outside_id).deleted_at is not None


def test_restore_deleted_rejects_wrong_group_and_live_minutes(service):
    group_id = uuid.uuid4()
    deleted_id, live_id = _create(service, group_id, "Törölt"), _create(service, group_id, "Élő")
    service.delete(ip=IP, minutes_id=deleted_id, group_id=group_id, actor_user_id=uuid.uuid4())

    for minutes_id, gid in ((deleted_id, uuid.uuid4()), (live_id, group_id)):
        with pytest.raises(Exception) as exc_info:
            service.restore_deleted(ip=IP, minutes_id=minutes_id, group_id=gid, actor_user_id=uuid.uuid4())
        assert _status_code(exc_info) == 404


def test_restore_deleted_refuses_to_create_two_live_versions(service, session_factory):
    group_id = uuid.uuid4()
    root_id = _create(service, group_id)
    _set(session_factory, root_id, status=Status.APPROVED)
    new_id = service.revise(ip=IP, minutes_id=root_id, group_id=group_id, actor_user_id=uuid.uuid4())
    actor = uuid.uuid4()

    # v2 (DRAFT) a kukába kerül, közben az archivált v1-ből új DRAFT (v3) készül.
    service.delete(ip=IP, minutes_id=new_id, group_id=group_id, actor_user_id=actor)
    service.restore(ip=IP, minutes_id=root_id, group_id=group_id, actor_user_id=actor)

    with pytest.raises(Exception) as exc_info:
        service.restore_deleted(ip=IP, minutes_id=new_id, group_id=group_id, actor_user_id=actor)
    assert (_status_code(exc_info), _detail(exc_info)) == (422, "minutes.restore_version_in_progress")


def test_deleted_version_is_not_counted_as_in_progress(service, session_factory):
    group_id = uuid.uuid4()
    root_id = _create(service, group_id)
    _set(session_factory, root_id, status=Status.APPROVED)
    new_id = service.revise(ip=IP, minutes_id=root_id, group_id=group_id, actor_user_id=uuid.uuid4())
    actor = uuid.uuid4()
    service.delete(ip=IP, minutes_id=new_id, group_id=group_id, actor_user_id=actor)

    assert [item.id for item in service.list_versions(ip=IP, minutes_id=root_id, group_id=group_id)] == [root_id]
    # A kukás DRAFT nem akadályozza a verzió-visszaállítást.
    assert service.restore(ip=IP, minutes_id=root_id, group_id=group_id, actor_user_id=actor) != new_id


# ----------------------------------------------------------------------
# Takarítás (végleges törlés a határidő után)
# ----------------------------------------------------------------------

def _purge(retention_days=None):
    return purge_module.PurgeExpiredMeetingMinutes(
        retention_days=retention_days or config.MINUTES_TRASH_RETENTION_DAYS)


def test_purge_removes_only_expired_trash_and_logs_it(service, session_factory, audit_log):
    group_id = uuid.uuid4()
    expired_id = _create(service, group_id, "Lejárt")
    recent_id = _create(service, group_id, "Friss törlés")
    live_id = _create(service, group_id, "Élő")
    actor = uuid.uuid4()
    for minutes_id in (expired_id, recent_id):
        service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor)
    _set(session_factory, expired_id, deleted_at=_now() - datetime.timedelta(days=config.MINUTES_TRASH_RETENTION_DAYS + 1))
    audit_log.clear()

    assert _purge() == 1

    assert _row(session_factory, expired_id) is None
    assert _row(session_factory, recent_id) is not None
    assert _row(session_factory, live_id) is not None
    assert [types for types, _ in audit_log] == ["PURGE"]
    assert str(expired_id) in audit_log[0][1] and "subject='Lejárt'" in audit_log[0][1]
    assert "deleted_by=" in audit_log[0][1] and str(actor) not in audit_log[0][1]
    assert len(_history(session_factory, group_id, Action.PURGED)) == 1
    # Az eredeti törlési audit-sor is megmarad.
    assert len(_history(session_factory, group_id, Action.DELETED)) == 2


def test_purge_keeps_a_root_while_other_versions_still_reference_it(service, session_factory):
    group_id = uuid.uuid4()
    root_id = _create(service, group_id)
    _set(session_factory, root_id, status=Status.APPROVED)
    child_id = service.revise(ip=IP, minutes_id=root_id, group_id=group_id, actor_user_id=uuid.uuid4())
    expired = _now() - datetime.timedelta(days=config.MINUTES_TRASH_RETENTION_DAYS + 5)
    # Csak a gyökér lejárt+kukás; a v2 él és rá hivatkozik.
    _set(session_factory, root_id, deleted_at=expired)

    assert _purge() == 0
    assert _row(session_factory, root_id) is not None
    assert _row(session_factory, child_id).root_minutes_id == root_id

    # Ha a v2 is lejárt+kukás, ugyanabban a menetben mindkettő törlődik (előbb a gyerek, aztán a gyökér).
    _set(session_factory, child_id, deleted_at=expired)
    assert _purge() == 2
    assert _row(session_factory, root_id) is None and _row(session_factory, child_id) is None


def test_purge_with_nothing_expired_is_a_noop(service, audit_log):
    group_id = uuid.uuid4()
    _create(service, group_id)
    assert _purge() == 0
    assert audit_log == []


def test_scheduler_runs_the_minutes_purge(monkeypatch):
    scheduler_module = importlib.import_module("services.scheduler")
    calls: list[int] = []
    monkeypatch.setattr(
        scheduler_module, "PurgeExpiredMeetingMinutes", lambda retention_days: calls.append(retention_days) or 0)

    scheduler = scheduler_module.CleanupScheduler.__new__(scheduler_module.CleanupScheduler)
    scheduler._cleanup_expired_minutes()

    assert calls == [config.MINUTES_TRASH_RETENTION_DAYS]


def test_logger_minutes_writes_a_typed_line(monkeypatch, tmp_path):
    logger_module = importlib.import_module("core.logger")
    target = tmp_path / "minutes.log"
    real_open = open
    monkeypatch.setattr(logger_module, "_ensure_log_dir", lambda: None)
    monkeypatch.setattr(
        logger_module, "open", lambda file, mode, encoding: real_open(target, mode, encoding=encoding),
        raising=False)

    logger_module.Logger().minutes("10.0.0.7", "DELETE", "(MINUTES_ID:abc) subject='x'")

    assert re.fullmatch(
        r"\[[^\]]+\] \[10\.0\.0\.7\] \[DELETE\] \(MINUTES_ID:abc\) subject='x'\n", target.read_text(encoding="utf-8"))


def test_logger_minutes_swallows_filesystem_errors(monkeypatch):
    logger_module = importlib.import_module("core.logger")

    def _boom(*_args, **_kwargs):
        raise PermissionError("nincs jog")

    monkeypatch.setattr(logger_module, "_ensure_log_dir", lambda: None)
    monkeypatch.setattr(logger_module, "open", _boom, raising=False)

    # A naplózási hiba nem törheti meg a felhasználói műveletet.
    logger_module.Logger().minutes(True, "PURGE", "x")
