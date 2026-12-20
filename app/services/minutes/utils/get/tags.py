from collections import defaultdict
from typing import Any, Iterable
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError
from db.session import SessionLocal
from models import meeting_minutes_model, meeting_minutes_tag_model

_Tag = meeting_minutes_tag_model.MeetingMinutesTag


def LoadTagsByMinutesIds(Session: OrmSession, minutes_ids: Iterable[UUID]) -> dict[UUID, list[str]]:
    """Egy lekérdezéssel az összes megadott jegyzőkönyv címkéi - nincs N+1.

    A sorrend a DB-collationtől független: `casefold` szerint rendezett (mint az add/remove válasza)."""
    ids = list(minutes_ids)
    tags_by_minutes: dict[UUID, list[str]] = defaultdict(list)
    if not ids:
        return tags_by_minutes
    rows = Session.query(_Tag.minutes_id, _Tag.name).filter(_Tag.minutes_id.in_(ids)).all()
    for minutes_id, name in rows:
        tags_by_minutes[minutes_id].append(name)
    for names in tags_by_minutes.values():
        names.sort(key=str.casefold)
    return tags_by_minutes


def ListMeetingMinutesTags(ip: str, group_id: UUID) -> list[dict[str, Any]]:
    """A csoport címkéi és hogy hány (nem törölt) jegyzőkönyvön szerepelnek - automatikus kiegészítéshez."""
    try:
        with SessionLocal() as Session:
            with Session.begin():
                rows = (
                    Session.query(func.min(_Tag.name), func.count(_Tag.id))
                    .join(meeting_minutes_model.MeetingMinutes,
                          meeting_minutes_model.MeetingMinutes.id == _Tag.minutes_id)
                    .filter(
                        _Tag.group_id == group_id,
                        meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                    )
                    .group_by(_Tag.name_key)
                    .all()
                )
                return sorted(
                    ({"name": name, "count": count} for name, count in rows),
                    key=lambda item: str(item["name"]).casefold())
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba a jegyzőkönyv-címkék lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
