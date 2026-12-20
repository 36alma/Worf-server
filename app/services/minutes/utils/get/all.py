from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from services.user.utils.get.user_fullname import GetUserFullName
from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import (
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_model,
    meeting_participant_model,
)
from models.files.files import Files
from schemas.JSON.minutes.agenda_item import AgendaItemSchema
from schemas.JSON.minutes.attachment import AttachmentSchema
from schemas.JSON.minutes.detail import MeetingMinutesDetailSchema
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from schemas.JSON.minutes.participant import ParticipantSchema
from services.minutes.utils.get.tags import LoadTagsByMinutesIds


def GetMeetingMinutesDetail(ip: str, minutes_id: UUID) -> MeetingMinutesDetailSchema:
    """Betölti a jegyzőkönyv fejlécét, napirendi pontjait, résztvevőit és
    mellékleteit egyetlen összeállított objektumba. Nincs ORM `relationship()`
    a modellek között - minden kapcsolódó adat explicit lekérdezéssel kerül
    elő, a Task/Calendar domain meglévő konvenciója szerint.
    """
    try:
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id,
                    meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                ).first()
                if db_minutes is None:
                    raise RecordNotFoundError(
                        ip=ip, message="A jegyzőkönyv nem található.", extra={"minutes_id": str(minutes_id)})

                minutes_schema = MeetingMinutesSchema.model_validate(db_minutes).model_copy(
                    update={"tags": LoadTagsByMinutesIds(Session, [minutes_id]).get(minutes_id, [])})

                db_agenda_items = (
                    Session.query(meeting_agenda_item_model.MeetingAgendaItem)
                    .filter(meeting_agenda_item_model.MeetingAgendaItem.minutes_id == minutes_id)
                    .order_by(meeting_agenda_item_model.MeetingAgendaItem.sort_order)
                    .all()
                )
                agenda_items = [
                    AgendaItemSchema.model_validate(db_agenda_item) for db_agenda_item in db_agenda_items
                ]

                db_participants = (
                    Session.query(meeting_participant_model.MeetingParticipant)
                    .filter(meeting_participant_model.MeetingParticipant.minutes_id == minutes_id)
                    .all()
                )
                participants: list[ParticipantSchema] = []
                for p in db_participants:
                    if not isinstance(p.display_name, str) and isinstance(p.user_id,UUID):
                        p.display_name = GetUserFullName(ip=ip,user_id=p.user_id)
                    participants.append(ParticipantSchema.model_validate(p))

                db_attachments = (
                    Session.query(meeting_attachment_model.MeetingAttachment, Files)
                    .join(Files, Files.id == meeting_attachment_model.MeetingAttachment.file_id)
                    .filter(meeting_attachment_model.MeetingAttachment.minutes_id == minutes_id)
                    .order_by(meeting_attachment_model.MeetingAttachment.created_at)
                    .all()
                )
                attachments = [
                    AttachmentSchema(
                        id=db_attachment.id,
                        minutes_id=db_attachment.minutes_id,
                        file_id=db_attachment.file_id,
                        label=db_attachment.label,
                        uploaded_by_user_id=db_attachment.uploaded_by_user_id,
                        created_at=db_attachment.created_at,
                        original_name=db_file.original_name,
                        mime_type=db_file.mime_type,
                        size_bytes=db_file.size_bytes,
                        file_uploaded_at=db_file.uploaded_at,
                    )
                    for db_attachment, db_file in db_attachments
                ]
                minute_taker_fullname = GetUserFullName(ip=ip,user_id=minutes_schema.minute_taker_id) if minutes_schema.minute_taker_id else None

                return MeetingMinutesDetailSchema(
                    **minutes_schema.model_dump(),
                    agenda_items=agenda_items,
                    participants=participants,
                    attachments=attachments,
                    minute_taker_fullname=minute_taker_fullname,
                )
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba jegyzőkönyv lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
