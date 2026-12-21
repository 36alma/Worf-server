import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_minutes_model


class CreateMeetingMinutes:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_id: UUID,
        subject: str,
        meeting_date: datetime.datetime,
        location: str | None,
        calendar_event_id: UUID | None,
        minute_taker_id: UUID | None,
        actor_user_id: UUID | None,
        root_minutes_id: UUID | None = None,
        version: int = 1,
    ) -> UUID:
        if not subject.strip():
            raise ValidationError(ip=ip, message="A tárgy (subject) nem lehet üres.", extra={})

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = meeting_minutes_model.MeetingMinutes(
                        root_minutes_id=root_minutes_id,
                        group_id=group_id,
                        calendar_event_id=calendar_event_id,
                        subject=subject.strip(),
                        meeting_date=meeting_date,
                        location=location,
                        minute_taker_id=minute_taker_id,
                        version=version,
                    )
                    Session.add(db_minutes)
                    Session.flush()
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=db_minutes.id,
                            group_id=group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.CREATED,
                            old_value=None,
                            new_value=None,
                        )
                    )
                    logger.info(ip, {"minutes_id": str(db_minutes.id)}, "Jegyzőkönyv létrehozva.")
                    return db_minutes.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen jegyzőkönyv létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba jegyzőkönyv létrehozáskor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
