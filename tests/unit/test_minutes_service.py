"""Jegyzőkönyv (meeting minutes) facade szolgáltatás unit tesztjei."""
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
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)
from models.files.files import Files  # noqa: E402

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_attachment_module = importlib.import_module("services.minutes.utils.create.attachment")
modify_minutes_module = importlib.import_module("services.minutes.utils.modify.minutes")
delete_minutes_module = importlib.import_module("services.minutes.utils.delete.minutes")
get_all_module = importlib.import_module("services.minutes.utils.get.all")
get_list_module = importlib.import_module("services.minutes.utils.get.list")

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
            meeting_agenda_item_model.MeetingAgendaItem.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
            Files.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in (
        minutes_module,
        create_minutes_module,
        create_attachment_module,
        modify_minutes_module,
        delete_minutes_module,
        get_all_module,
        get_list_module,
    ):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    # A jegyzőkönyvvezető teljes nevét a user-tábla adná; a tesztben nincs user-tábla.
    monkeypatch.setattr(get_all_module, "GetUserFullName", lambda **_: None)
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create(service, group_id, subject="Havi gyűlés"):
    return service.create(
        ip=IP,
        group_id=group_id,
        subject=subject,
        meeting_date=_now(),
        actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def test_create_minutes_returns_id_with_draft_status(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    assert isinstance(minutes_id, uuid.UUID)

    with session_factory() as session:
        db_minutes = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
        assert db_minutes is not None
        assert db_minutes.status == meeting_minutes_model.MeetingMinutesStatus.DRAFT
        assert db_minutes.version == 1

        history_rows = session.query(meeting_minutes_history_model.MeetingMinutesHistory).filter(
            meeting_minutes_history_model.MeetingMinutesHistory.minutes_id == minutes_id).all()
        assert len(history_rows) == 1
        assert history_rows[0].action_type == (
            meeting_minutes_history_model.MeetingMinutesHistoryActionType.CREATED)


def test_modify_minutes_updates_subject_and_records_history(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    changes = service.modify(
        ip=IP, minutes_id=minutes_id, group_id=group_id,
        actor_user_id=uuid.uuid4(), subject="Módosított tárgy",
    )
    assert changes == ["subject"]

    with session_factory() as session:
        db_minutes = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
        assert db_minutes.subject == "Módosított tárgy"


def test_modify_minutes_wrong_group_raises_404(service):
    group_id = uuid.uuid4()
    other_group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.modify(
            ip=IP, minutes_id=minutes_id, group_id=other_group_id,
            actor_user_id=uuid.uuid4(), subject="Nem kellene sikerülnie",
        )
    assert getattr(exc_info.value, "status_code", None) == 404


def test_delete_minutes_moves_row_to_trash(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    actor_user_id = uuid.uuid4()

    deleted = service.delete(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
    assert deleted is True

    with session_factory() as session:
        # Soft delete: a sor megmarad, csak a kukába kerül.
        db_minutes = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
        assert db_minutes is not None
        assert db_minutes.deleted_at is not None
        assert db_minutes.deleted_by_id == actor_user_id
        history_rows = session.query(meeting_minutes_history_model.MeetingMinutesHistory).filter(
            meeting_minutes_history_model.MeetingMinutesHistory.group_id == group_id).all()
        deleted_rows = [
            row for row in history_rows
            if row.action_type == meeting_minutes_history_model.MeetingMinutesHistoryActionType.DELETED
        ]
        assert len(deleted_rows) == 1

    # A kukába tett jegyzőkönyv az élő végpontok számára nem létezik.
    with pytest.raises(Exception) as exc_info:
        service.get(ip=IP, minutes_id=minutes_id, group_id=group_id)
    assert getattr(exc_info.value, "status_code", None) == 404


def test_delete_approved_minutes_is_allowed_but_pending_is_rejected(service, session_factory):
    group_id = uuid.uuid4()
    approved_id = _create(service, group_id, subject="Jóváhagyott")
    pending_id = _create(service, group_id, subject="Véleményezés alatt")

    with session_factory() as session:
        with session.begin():
            session.get(meeting_minutes_model.MeetingMinutes, approved_id).status = (
                meeting_minutes_model.MeetingMinutesStatus.APPROVED)
            session.get(meeting_minutes_model.MeetingMinutes, pending_id).status = (
                meeting_minutes_model.MeetingMinutesStatus.PENDING_APPROVAL)

    assert service.delete(ip=IP, minutes_id=approved_id, group_id=group_id, actor_user_id=uuid.uuid4()) is True

    with pytest.raises(Exception) as exc_info:
        service.delete(ip=IP, minutes_id=pending_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 422

    with session_factory() as session:
        assert session.get(meeting_minutes_model.MeetingMinutes, pending_id).deleted_at is None


def test_get_minutes_returns_detail_with_empty_children(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id, subject="Részletes lekérdezés")

    detail = service.get(ip=IP, minutes_id=minutes_id, group_id=group_id)
    assert detail.subject == "Részletes lekérdezés"
    assert detail.agenda_items == []
    assert detail.participants == []
    assert detail.attachments == []


def test_get_minutes_returns_attachment_file_metadata(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    file_id = uuid.uuid4()
    uploaded_at = datetime.datetime(2026, 9, 19, 14, 32, 7)
    with session_factory() as session:
        with session.begin():
            session.add(Files(
                id=file_id,
                original_name="jelenleti_iv.pdf",
                mime_type="application/pdf",
                size_bytes=2048,
                owner_id=uuid.uuid4(),
                scope="group",
                group_id=group_id,
                uploaded_at=uploaded_at,
            ))
    service.link_attachment(
        ip=IP, minutes_id=minutes_id, group_id=group_id, file_id=file_id,
        actor_user_id=uuid.uuid4(), label="Jelenléti ív")

    detail = service.get(ip=IP, minutes_id=minutes_id, group_id=group_id)

    assert len(detail.attachments) == 1
    attachment = detail.attachments[0]
    assert attachment.file_id == file_id
    assert attachment.label == "Jelenléti ív"
    assert attachment.original_name == "jelenleti_iv.pdf"
    assert attachment.mime_type == "application/pdf"
    assert attachment.size_bytes == 2048
    assert attachment.file_uploaded_at == uploaded_at


def test_list_minutes_filters_by_group(service):
    group_id = uuid.uuid4()
    other_group_id = uuid.uuid4()
    _create(service, group_id, subject="Ebben a csoportban")
    _create(service, other_group_id, subject="Másik csoport")

    result = service.list_minutes(ip=IP, group_id=group_id)
    assert result["total_minutes"] == 1
    assert result["minutes"][0].subject == "Ebben a csoportban"
