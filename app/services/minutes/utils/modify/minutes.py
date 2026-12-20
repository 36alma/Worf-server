import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model
from services.minutes.utils.guards import ensure_minutes_is_draft


_FIELD_SPECS: list[tuple[str, type]] = [
    ("subject", str),
    ("location", str),
    ("meeting_date", datetime.datetime),
    ("calendar_event_id", UUID),
    ("minute_taker_id", UUID),
]


def _serialize_field_value(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "value"):
        try:
            return str(cast(Any, value).value)
        except Exception:
            return str(value)
    return str(value)


class ModifyMeetingMinutes:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        actor_user_id: UUID | None,
        subject: str | None = None,
        location: str | None = None,
        meeting_date: datetime.datetime | None = None,
        calendar_event_id: UUID | None = None,
        minute_taker_id: UUID | None = None,
    ) -> list[str] | None:
        field_values: dict[str, object] = {
            "subject": subject,
            "location": location,
            "meeting_date": meeting_date,
            "calendar_event_id": calendar_event_id,
            "minute_taker_id": minute_taker_id,
        }
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = ensure_minutes_is_draft(Session, ip, minutes_id)

                    changes: list[str] = []
                    for field_name, field_type in _FIELD_SPECS:
                        value = field_values[field_name]
                        if isinstance(value, field_type):
                            old_value = getattr(db_minutes, field_name)
                            if old_value != value:
                                setattr(db_minutes, field_name, value)
                                changes.append(field_name)
                                Session.add(
                                    meeting_minutes_history_model.MeetingMinutesHistory(
                                        minutes_id=minutes_id,
                                        group_id=db_minutes.group_id,
                                        user_id=actor_user_id,
                                        action_type=meeting_minutes_history_model
                                        .MeetingMinutesHistoryActionType.FIELD_CHANGED,
                                        old_value=f"{field_name}={_serialize_field_value(old_value)}",
                                        new_value=f"{field_name}={_serialize_field_value(value)}",
                                    )
                                )

                    if changes:
                        db_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(
                            ip,
                            {"changes": changes, "minutes_id": str(minutes_id)},
                            "Jegyzőkönyv módosítva.",
                        )
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen jegyzőkönyv módosítás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba jegyzőkönyv módosításakor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)},
            )
