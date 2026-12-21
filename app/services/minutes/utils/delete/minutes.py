import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError, config
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_minutes_model
from services.minutes.utils.audit import LogMinutesAudit, MinutesHistoryRow
from services.minutes.utils.error_codes import MinutesErrorCode
from services.minutes.utils.guards import get_live_minutes


class DeleteMeetingMinutes:
    """Soft delete: a sor a kukába kerül (`deleted_at`), `MINUTES_TRASH_RETENTION_DAYS` napig
    visszaállítható, utána a takarító véglegesen törli. Véleményezés alatt álló
    (PENDING_APPROVAL) jegyzőkönyv nem törölhető - előbb vissza kell hívni."""

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        actor_user_id: UUID | None,
    ) -> Literal[True]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = get_live_minutes(Session, ip, minutes_id)
                    if db_minutes.status == meeting_minutes_model.MeetingMinutesStatus.PENDING_APPROVAL:
                        raise ValidationError(
                            ip=ip,
                            message="Véleményezés alatt álló jegyzőkönyv nem törölhető; előbb hívd vissza.",
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.DELETE_INVALID_STATE,
                        )
                    now = datetime.datetime.now(config.Timezone_OBJ)
                    db_minutes.deleted_at = now
                    db_minutes.deleted_by_id = actor_user_id
                    db_minutes.updated_at = now
                    Session.add(MinutesHistoryRow(
                        db_minutes,
                        meeting_minutes_history_model.MeetingMinutesHistoryActionType.DELETED,
                        actor_user_id,
                        old_value=db_minutes.subject,
                    ))
                    group_id, subject, status = db_minutes.group_id, db_minutes.subject, db_minutes.status.value
            LogMinutesAudit(
                ip, "DELETE", minutes_id, group_id, actor_user_id, subject, status,
                detail=f" restorable_days={config.MINUTES_TRASH_RETENTION_DAYS}")
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba jegyzőkönyv törlésekor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
