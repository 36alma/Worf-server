from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import meeting_attachment_model, meeting_minutes_history_model, meeting_minutes_model
from models.files.files import Files


class LinkAttachment:
    """Meglévő, már feltöltött `Files` sort csatol egy jegyzőkönyvhöz.

    Szándékosan NEM ellenőrzi, hogy a jegyzőkönyv DRAFT állapotban van-e -
    a melléklet (forrásdokumentum, jelenléti ív, exportált PDF) bármikor
    csatolható, függetlenül a tartalom (napirendi pontok stb.) zároltságától.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        file_id: UUID,
        actor_user_id: UUID | None,
        label: str | None = None,
        content_hash: str | None = None,
    ) -> UUID:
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

                    db_file = Session.query(Files).filter(
                        Files.id == file_id, Files.deleted_at.is_(None)).first()
                    if db_file is None:
                        raise RecordNotFoundError(
                            ip=ip, message="A fájl nem található.", extra={"file_id": str(file_id)})
                    if db_file.group_id != db_minutes.group_id:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A fájl nem ebbe a csoportba tartozik.",
                            extra={"file_id": str(file_id), "minutes_id": str(minutes_id)},
                        )

                    db_attachment = meeting_attachment_model.MeetingAttachment(
                        minutes_id=minutes_id,
                        file_id=file_id,
                        label=label,
                        content_hash=content_hash,
                        uploaded_by_user_id=actor_user_id,
                    )
                    Session.add(db_attachment)
                    Session.flush()
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=minutes_id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.ATTACHMENT_ADDED,
                            old_value=None,
                            new_value=label or str(file_id),
                        )
                    )
                    logger.info(ip, {"attachment_id": str(db_attachment.id)}, "Melléklet csatolva.")
                    return db_attachment.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen melléklet csatolás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba melléklet csatoláskor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
