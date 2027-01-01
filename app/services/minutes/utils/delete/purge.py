from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import config, logger
from core.logger import user_alias
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_minutes_model
from services.minutes.utils.audit import LogMinutesAudit, MinutesHistoryRow

_MinutesRow = meeting_minutes_model.MeetingMinutes


def _is_referenced_root(Session: OrmSession, db_minutes: _MinutesRow) -> bool:
    """Gyökér sor, amire még más verzió mutat (`root_minutes_id`) - törlése szétverné a láncot."""
    if db_minutes.root_minutes_id is not None:
        return False
    return Session.query(_MinutesRow.id).filter(_MinutesRow.root_minutes_id == db_minutes.id).first() is not None


def PurgeExpiredMeetingMinutes(retention_days: int) -> int:
    """A `retention_days` napnál régebben kukába tett jegyzőkönyvek végleges törlése.

    A takarító (CleanupScheduler) hívja. A törlés audit-sora (history) a
    `minutes_id` SET NULL FK miatt túléli a sort, a művelet a `minutes.log`-ba is bekerül.
    A verzióláncok gyökér sora (`root_minutes_id IS NULL`) addig marad, amíg más sor még
    rá mutat - különben a SET NULL szétverné a láncot; a következő futás törli.
    """
    cutoff = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=retention_days)
    audit_rows: list[dict[str, Any]] = []
    try:
        with SessionLocal() as Session:
            with Session.begin():
                expired = (
                    Session.query(_MinutesRow)
                    .filter(_MinutesRow.deleted_at.is_not(None), _MinutesRow.deleted_at < cutoff)
                    # nem-gyökér verziók előre, hogy a gyökér ugyanebben a menetben is törölhető legyen
                    .order_by(_MinutesRow.root_minutes_id.is_(None), _MinutesRow.deleted_at)
                    .all()
                )
                for db_minutes in expired:
                    if _is_referenced_root(Session, db_minutes):
                        continue
                    # a naplózáshoz szükséges értékek a törlés ELŐTT kimentve
                    audit_rows.append({
                        "minutes_id": db_minutes.id,
                        "group_id": db_minutes.group_id,
                        "subject": db_minutes.subject,
                        "status": db_minutes.status.value,
                        "detail": f" deleted_at={db_minutes.deleted_at} deleted_by={user_alias(db_minutes.deleted_by_id) if db_minutes.deleted_by_id else '-'}",
                    })
                    Session.add(MinutesHistoryRow(
                        db_minutes,
                        meeting_minutes_history_model.MeetingMinutesHistoryActionType.PURGED,
                        None,
                        old_value=db_minutes.subject,
                    ))
                    # előbb a history-sor kerüljön be, csak utána törlődjön a szülő (a FK SET NULL-ra áll)
                    audit.record(Session, AuditAction.MINUTES_PURGED, actor_type="system", target_type="minutes",
                                 target_id=db_minutes.id, group_id=db_minutes.group_id)
                    Session.flush()
                    Session.delete(db_minutes)
                    Session.flush()
    except SQLAlchemyError as exc:
        logger.error(True, {"error_type": type(exc).__name__, "error_message": str(exc)}, "Jegyzőkönyv-kuka takarítás adatbázishiba.")
        return 0
    for row in audit_rows:
        LogMinutesAudit(
            True, "PURGE", row["minutes_id"], row["group_id"], None, row["subject"], row["status"],
            detail=row["detail"])
    return len(audit_rows)
