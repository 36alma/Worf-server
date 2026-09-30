"""Idempotens PDF-export: azonos tartalomra ugyanaz a fájl, módosításra vagy kukába tett fájlra új."""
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
    Files,
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")
export_module = importlib.import_module("services.minutes.export.service")

IP = "127.0.0.1"

_SESSION_MODULES = (
    "services.minutes.minutes",
    "services.minutes.utils.create.minutes",
    "services.minutes.utils.create.agenda_item",
    "services.minutes.utils.create.attachment",
    "services.minutes.utils.get.all",
    "services.minutes.utils.modify.minutes",
    "services.minutes.utils.modify.agenda_item",
)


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


class _Harness:
    """A PDF-render és az objektum-tároló nélkül: csak a gyorsítótár-logikát vizsgáljuk."""

    def __init__(self, service, session_factory, group_id, minutes_id):
        self.service = service
        self.factory = session_factory
        self.group_id = group_id
        self.minutes_id = minutes_id
        self.renders = 0
        self.persisted: list[uuid.UUID] = []

    def fake_render(self, ip, html):
        self.renders += 1
        return b"%PDF-teszt"

    def fake_persist(self, ip, group_id, actor_user_id, subject, pdf_bytes):
        file_id = uuid.uuid4()
        with self.factory() as session:
            session.add(Files(
                id=file_id, original_name="export.pdf", mime_type="application/pdf",
                size_bytes=len(pdf_bytes), owner_id=actor_user_id, scope="group", group_id=group_id,
                uploaded_at=datetime.datetime(2026, 9, 19, 12, 0, 0),
            ))
            session.commit()
        self.persisted.append(file_id)
        return file_id

    def export(self):
        return export_module.MinutesPdfExportService.export(
            ip=IP, minutes_id=self.minutes_id, group_id=self.group_id, actor_user_id=uuid.uuid4())


@pytest.fixture()
def harness(monkeypatch, session_factory):
    for module_name in _SESSION_MODULES:
        monkeypatch.setattr(importlib.import_module(module_name), "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    monkeypatch.setattr(importlib.import_module("services.minutes.utils.get.all"), "GetUserFullName", lambda **_: "Név")
    monkeypatch.setattr(importlib.import_module("services.minutes.export.pdf"), "GetUserFullName", lambda **_: "Név")
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)

    service = minutes_module.MeetingMinutesServices()
    group_id = uuid.uuid4()
    minutes_id = service.create(
        ip=IP, group_id=group_id, subject="Export teszt",
        meeting_date=datetime.datetime(2026, 9, 12, 16, 0, tzinfo=datetime.timezone.utc),
        actor_user_id=uuid.uuid4(), minute_taker_id=uuid.uuid4(),
    )
    harness = _Harness(service, session_factory, group_id, minutes_id)
    monkeypatch.setattr(export_module, "MeetingMinutesPdfRender", harness.fake_render)
    monkeypatch.setattr(export_module, "PersistMeetingMinutesPdf", harness.fake_persist)
    return harness


def _attachments(session_factory, minutes_id):
    with session_factory() as session:
        return session.query(meeting_attachment_model.MeetingAttachment).filter(
            meeting_attachment_model.MeetingAttachment.minutes_id == minutes_id).all()


def test_first_export_creates_and_attaches_a_file(harness, session_factory):
    file_id, cached = harness.export()

    assert cached is False
    assert harness.renders == 1
    attachments = _attachments(session_factory, harness.minutes_id)
    assert [(a.file_id, a.label) for a in attachments] == [(file_id, "Exportált PDF")]
    assert attachments[0].content_hash and len(attachments[0].content_hash) == 64


def test_second_export_of_unchanged_content_reuses_the_file(harness, session_factory):
    first_file_id, _ = harness.export()

    second_file_id, cached = harness.export()

    assert cached is True
    assert second_file_id == first_file_id
    assert harness.renders == 1                      # a PDF-et nem renderelte újra
    assert len(harness.persisted) == 1
    assert len(_attachments(session_factory, harness.minutes_id)) == 1


def test_changed_content_produces_a_new_export(harness, session_factory):
    first_file_id, _ = harness.export()
    harness.service.modify(
        ip=IP, minutes_id=harness.minutes_id, group_id=harness.group_id, actor_user_id=uuid.uuid4(),
        subject="Megváltozott tárgy")

    second_file_id, cached = harness.export()

    assert cached is False
    assert second_file_id != first_file_id
    assert len(_attachments(session_factory, harness.minutes_id)) == 2
    # a változatlan új állapot újra a gyorsítótárból jön
    assert harness.export() == (second_file_id, True)


def test_a_trashed_export_is_not_reused(harness, session_factory):
    first_file_id, _ = harness.export()
    with session_factory() as session:
        session.get(Files, first_file_id).deleted_at = datetime.datetime(2026, 9, 19, 13, 0, 0)
        session.commit()

    second_file_id, cached = harness.export()

    assert cached is False
    assert second_file_id != first_file_id


def test_an_unlinked_export_is_not_reused(harness, session_factory):
    harness.export()
    with session_factory() as session:
        session.query(meeting_attachment_model.MeetingAttachment).delete()
        session.commit()

    _, cached = harness.export()

    assert cached is False
    assert harness.renders == 2


def test_attaching_other_files_does_not_invalidate_the_cache(harness, session_factory):
    """A PDF nem listázza a mellékleteket: egy új melléklet csatolása nem érvényteleníti a cache-t."""
    first_file_id, _ = harness.export()
    other_file_id = harness.fake_persist(IP, harness.group_id, uuid.uuid4(), "másik", b"x")
    harness.service.link_attachment(
        ip=IP, minutes_id=harness.minutes_id, group_id=harness.group_id, file_id=other_file_id,
        actor_user_id=None, label="Jelenléti ív")

    assert harness.export() == (first_file_id, True)


def test_export_of_another_groups_minutes_is_not_found(harness):
    with pytest.raises(Exception) as exc_info:
        export_module.MinutesPdfExportService.export(
            ip=IP, minutes_id=harness.minutes_id, group_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    assert exc_info.value.status_code == 404
