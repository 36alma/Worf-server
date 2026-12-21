import math
from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import meeting_minutes_model
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from services.minutes.utils.get.tags import LoadTagsByMinutesIds
from services.minutes.utils.trash import TrashExpiresAt

_MinutesRow = meeting_minutes_model.MeetingMinutes


def ListTrashedMeetingMinutes(
    ip: str,
    group_id: UUID,
    retention_days: int,
    page_number: int = 1,
    load_number: int = 20,
) -> dict[str, Any]:
    """A csoport kukába tett jegyzőkönyvei (legutóbb törölt elöl), a visszaállítási határidővel."""
    if page_number <= 0:
        raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
    if not 1 <= load_number <= 100:
        raise ValidationError(ip=ip, message="A betöltési méret 1 és 100 között kell legyen.", extra={})

    filters = [_MinutesRow.group_id == group_id, _MinutesRow.deleted_at.is_not(None)]
    try:
        with SessionLocal() as Session:
            with Session.begin():
                total_minutes = Session.query(_MinutesRow).filter(*filters).count()
                total_pages = math.ceil(total_minutes / load_number) if total_minutes else 0
                db_rows = (
                    Session.query(_MinutesRow)
                    .filter(*filters)
                    .order_by(_MinutesRow.deleted_at.desc())
                    .offset((page_number - 1) * load_number)
                    .limit(load_number)
                    .all()
                )
                tags_by_minutes = LoadTagsByMinutesIds(Session, [row.id for row in db_rows])
                items: list[dict[str, Any]] = []
                for row in db_rows:
                    payload = MeetingMinutesSchema.model_validate(row).model_dump()
                    payload["tags"] = tags_by_minutes.get(row.id, [])
                    payload["deleted_by_id"] = row.deleted_by_id
                    payload["restorable_until"] = (
                        TrashExpiresAt(row.deleted_at, retention_days) if row.deleted_at else None)
                    items.append(payload)
                return {
                    "minutes": items,
                    "total_minutes": total_minutes,
                    "total_pages": total_pages,
                    "current_page": page_number,
                }
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba a jegyzőkönyv-kuka lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
