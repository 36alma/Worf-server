import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, RecordNotFoundError, ValidationError, config
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_minutes_model
from services.minutes.utils.audit import LogMinutesAudit, MinutesHistoryRow
from services.minutes.utils.error_codes import MinutesErrorCode
from services.minutes.utils.trash import TrashExpiresAt

_MinutesRow = meeting_minutes_model.MeetingMinutes
_Status = meeting_minutes_model.MeetingMinutesStatus

# Ezekből egy verzióláncban egyszerre csak egy lehet "élő" - a kukából visszaállítás ezt nem borítja fel.
_CURRENT_STATUSES = (_Status.DRAFT, _Status.PENDING_APPROVAL, _Status.APPROVED)


def _has_live_current_sibling(Session: OrmSession, db_minutes: _MinutesRow) -> bool:
    root_minutes_id = db_minutes.root_minutes_id or db_minutes.id
    return Session.query(_MinutesRow.id).filter(
        _MinutesRow.group_id == db_minutes.group_id,
        _MinutesRow.id != db_minutes.id,
        _MinutesRow.deleted_at.is_(None),
        _MinutesRow.status.in_(_CURRENT_STATUSES),
        or_(_MinutesRow.id == root_minutes_id, _MinutesRow.root_minutes_id == root_minutes_id),
    ).first() is not None


class RestoreDeletedMeetingMinutes:
    """Kukába tett jegyzőkönyv visszaállítása a `retention_days` napos határidőn belül."""

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        actor_user_id: UUID | None,
        retention_days: int,
    ) -> Literal[True]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = Session.query(_MinutesRow).filter(
                        _MinutesRow.id == minutes_id,
                        _MinutesRow.group_id == group_id,
                        _MinutesRow.deleted_at.is_not(None),
                    ).first()
                    if db_minutes is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A jegyzőkönyv nem található a kukában.",
                            extra={"minutes_id": str(minutes_id), "group_id": str(group_id)},
                        )
                    now = datetime.datetime.now(config.Timezone_OBJ)
                    deleted_at = db_minutes.deleted_at
                    if deleted_at is not None and TrashExpiresAt(deleted_at, retention_days) < now:
                        raise ValidationError(
                            ip=ip,
                            message=(
                                "A jegyzőkönyv törlése óta több mint "
                                f"{retention_days} nap telt el, már nem állítható vissza."
                            ),
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.TRASH_RESTORE_EXPIRED,
                        )
                    if db_minutes.status != _Status.ARCHIVED and _has_live_current_sibling(Session, db_minutes):
                        raise ValidationError(
                            ip=ip,
                            message=(
                                "A jegyzőkönyv verziólánca már tartalmaz egy "
                                "élő (DRAFT/PENDING_APPROVAL/APPROVED) verziót; a visszaállítás nem lehetséges."
                            ),
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.RESTORE_VERSION_IN_PROGRESS,
                        )
                    db_minutes.deleted_at = None
                    db_minutes.deleted_by_id = None
                    db_minutes.updated_at = now
                    Session.add(MinutesHistoryRow(
                        db_minutes,
                        meeting_minutes_history_model.MeetingMinutesHistoryActionType.UNDELETED,
                        actor_user_id,
                        new_value=db_minutes.subject,
                    ))
                    subject, status = db_minutes.subject, db_minutes.status.value
            LogMinutesAudit(ip, "RESTORE", minutes_id, group_id, actor_user_id, subject, status)
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba jegyzőkönyv kukából visszaállításakor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
