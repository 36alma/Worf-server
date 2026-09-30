"""Jegyzőkönyv PDF export (WeasyPrint render) unit tesztjei."""
import datetime
import importlib
import uuid

from conftest import _prepare_env

_prepare_env()

pdf_module = importlib.import_module("services.minutes.export.pdf")
detail_schema_module = importlib.import_module("schemas.JSON.minutes.detail")
agenda_item_schema_module = importlib.import_module("schemas.JSON.minutes.agenda_item")
participant_schema_module = importlib.import_module("schemas.JSON.minutes.participant")

MeetingMinutesDetailSchema = detail_schema_module.MeetingMinutesDetailSchema
AgendaItemSchema = agenda_item_schema_module.AgendaItemSchema
ParticipantSchema = participant_schema_module.ParticipantSchema


def _build_detail() -> MeetingMinutesDetailSchema:
    now = datetime.datetime.now(datetime.timezone.utc)
    minutes_id = uuid.uuid4()
    agenda_item = AgendaItemSchema(
        id=uuid.uuid4(),
        minutes_id=minutes_id,
        sort_order=1,
        title="Gólyaavató – tanári észrevételek",
        content_html="<p>Elhangzott néhány észrevétel.</p><p>A javaslatok elfogadva.</p>",
        created_at=now,
        updated_at=now,
    )
    participant = ParticipantSchema(
        id=uuid.uuid4(),
        minutes_id=minutes_id,
        display_name="Teszt Elek",
        role="CHAIR",
        created_at=now,
    )
    return MeetingMinutesDetailSchema(
        id=minutes_id,
        group_id=uuid.uuid4(),
        subject="Teszt gyűlés",
        meeting_date=now,
        location="Díszterem",
        status="DRAFT",
        version=1,
        created_at=now,
        updated_at=now,
        agenda_items=[agenda_item],
        participants=[participant],
        attachments=[],
    )


def test_export_produces_valid_pdf_bytes():
    detail = _build_detail()
    pdf_bytes = pdf_module.MeetingMinutesPdfExport(ip="127.0.0.1", minutes_detail=detail)
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 100
