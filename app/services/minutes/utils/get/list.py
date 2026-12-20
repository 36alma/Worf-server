import datetime
import math
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, select
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import MeetingMinutesStatus, meeting_minutes_model, meeting_minutes_tag_model
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from services.minutes.utils.get.tags import LoadTagsByMinutesIds

_MinutesRow = meeting_minutes_model.MeetingMinutes
_Tag = meeting_minutes_tag_model.MeetingMinutesTag


def _build_filters(
    group_id: UUID,
    status: MeetingMinutesStatus | None,
    date_from: datetime.datetime | None,
    date_to: datetime.datetime | None,
    tag: str | None,
    archived: bool | None,
    calendar_event_id: UUID | None = None,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [_MinutesRow.group_id == group_id, _MinutesRow.deleted_at.is_(None)]
    if status is not None:
        filters.append(_MinutesRow.status == status)
    if date_from is not None:
        filters.append(_MinutesRow.meeting_date >= date_from)
    if date_to is not None:
        filters.append(_MinutesRow.meeting_date <= date_to)
    if calendar_event_id is not None:
        filters.append(_MinutesRow.calendar_event_id == calendar_event_id)
    if archived is not None:
        filters.append(_MinutesRow.archived_at.is_not(None) if archived else _MinutesRow.archived_at.is_(None))
    if tag is not None:
        # IN-alkérdés (nem join), így a count() nem duplázódik, és nem kell distinct
        tag_key = " ".join(tag.split()).casefold()
        filters.append(_MinutesRow.id.in_(
            select(_Tag.minutes_id).where(_Tag.group_id == group_id, _Tag.name_key == tag_key)))
    return filters


def ListMeetingMinutes(
    ip: str,
    group_id: UUID,
    page_number: int = 1,
    load_number: int = 20,
    status: MeetingMinutesStatus | None = None,
    date_from: datetime.datetime | None = None,
    date_to: datetime.datetime | None = None,
    tag: str | None = None,
    archived: bool | None = False,
    calendar_event_id: UUID | None = None,
) -> dict[str, Any]:
    """`archived`: False = csak a nem archivált (alap), True = csak az archivált, None = mind.
    A kukába tett (soft delete) jegyzőkönyvek sosem szerepelnek - azok a kuka-listában vannak."""
    if page_number <= 0:
        raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
    if not 1 <= load_number <= 100:
        raise ValidationError(ip=ip, message="A betöltési méret 1 és 100 között kell legyen.", extra={})

    filters = _build_filters(group_id, status, date_from, date_to, tag, archived, calendar_event_id)

    try:
        with SessionLocal() as Session:
            with Session.begin():
                total_minutes = Session.query(_MinutesRow).filter(*filters).count()
                total_pages = math.ceil(total_minutes / load_number) if total_minutes else 0

                db_rows = (
                    Session.query(_MinutesRow)
                    .filter(*filters)
                    .order_by(_MinutesRow.meeting_date.desc())
                    .offset((page_number - 1) * load_number)
                    .limit(load_number)
                    .all()
                )
                tags_by_minutes = LoadTagsByMinutesIds(Session, [row.id for row in db_rows])
                return {
                    "minutes": [
                        MeetingMinutesSchema.model_validate(row).model_copy(
                            update={"tags": tags_by_minutes.get(row.id, [])})
                        for row in db_rows
                    ],
                    "total_minutes": total_minutes,
                    "total_pages": total_pages,
                    "current_page": page_number,
                }
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba jegyzőkönyv-lista lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
