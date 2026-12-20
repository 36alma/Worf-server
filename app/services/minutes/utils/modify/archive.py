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

_ActionType = meeting_minutes_history_model.MeetingMinutesHistoryActionType


class ArchiveMeetingMinutes:
    """Felhasználói archiválás: `archived_at` jelző (NEM az ARCHIVED státusz). Az archivált
    jegyzőkönyv kimarad az alap listából és írásvédett. Véleményezés alatt nem archiválható."""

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
                    if db_minutes.archived_at is not None:
                        raise ValidationError(
                            ip=ip,
                            message="A jegyzőkönyv már archivált.",
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.ARCHIVE_INVALID_STATE,
                        )
                    if db_minutes.status == meeting_minutes_model.MeetingMinutesStatus.PENDING_APPROVAL:
                        raise ValidationError(
                            ip=ip,
                            message=(
                                "Véleményezés alatt álló jegyzőkönyv "
                                "nem archiválható; előbb hívd vissza."
                            ),
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.ARCHIVE_INVALID_STATE,
                        )
                    now = datetime.datetime.now(config.Timezone_OBJ)
                    db_minutes.archived_at = now
                    db_minutes.archived_by_id = actor_user_id
                    db_minutes.updated_at = now
                    Session.add(MinutesHistoryRow(
                        db_minutes, _ActionType.ARCHIVED, actor_user_id, old_value=db_minutes.subject))
                    group_id, subject, status = db_minutes.group_id, db_minutes.subject, db_minutes.status.value
            LogMinutesAudit(ip, "ARCHIVE", minutes_id, group_id, actor_user_id, subject, status)
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba jegyzőkönyv archiválásakor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})


class UnarchiveMeetingMinutes:
    """Az archiválás visszavonása: a jegyzőkönyv újra megjelenik az alap listában és módosítható."""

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
                    if db_minutes.archived_at is None:
                        raise ValidationError(
                            ip=ip,
                            message="A jegyzőkönyv nincs archiválva.",
                            extra={"minutes_id": str(minutes_id)},
                            client_message=MinutesErrorCode.NOT_ARCHIVED,
                        )
                    db_minutes.archived_at = None
                    db_minutes.archived_by_id = None
                    db_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                    Session.add(MinutesHistoryRow(
                        db_minutes, _ActionType.UNARCHIVED, actor_user_id, new_value=db_minutes.subject))
                    group_id, subject, status = db_minutes.group_id, db_minutes.subject, db_minutes.status.value
            LogMinutesAudit(ip, "UNARCHIVE", minutes_id, group_id, actor_user_id, subject, status)
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba az archiválás visszavonásakor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
