from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import meeting_attachment_model, meeting_minutes_history_model, meeting_minutes_model


class UnlinkAttachment:
    """Csak a `meeting_attachment` join-sort törli - a mögöttes `Files` rekordot nem."""

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        attachment_id: UUID,
        actor_user_id: UUID | None,
    ) -> Literal[True]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_attachment = Session.query(meeting_attachment_model.MeetingAttachment).filter(
                        meeting_attachment_model.MeetingAttachment.id == attachment_id,
                    ).first()
                    if db_attachment is None:
                        raise RecordNotFoundError(
                            ip=ip, message="A melléklet nem található.", extra={"attachment_id": str(attachment_id)})
                    db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                        meeting_minutes_model.MeetingMinutes.id == db_attachment.minutes_id,
                        meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                    ).first()
                    if db_minutes is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A szülő jegyzőkönyv nem található.",
                            extra={"attachment_id": str(attachment_id)},
                        )
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=db_minutes.id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.ATTACHMENT_REMOVED,
                            old_value=db_attachment.label or str(db_attachment.file_id),
                            new_value=None,
                        )
                    )
                    Session.delete(db_attachment)
                    logger.info(ip, {"attachment_id": str(attachment_id)}, "Melléklet leválasztva.")
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba melléklet leválasztásakor.",
                extra={"error_type": type(exc).__name__, "attachment_id": str(attachment_id), "error_message": str(exc)},
            )
