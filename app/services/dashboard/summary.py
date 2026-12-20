import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import group_members_models
from services.group.utils.get.calendar.upcoming import ListUpcomingOccurrences
from services.minutes.utils.get.pending_witness import ListPendingWitnessMinutesAllGroups
from services.task.utils.get.panel_all import AssignedTaskCounts
from utils.isoutc import IsoUtc

UPCOMING_EVENTS_DAYS = 7


def _group_count(ip: str, user_id: UUID) -> int:
    try:
        with SessionLocal() as Session:
            count = Session.query(func.count(group_members_models.GroupMembers.id)).filter(
                group_members_models.GroupMembers.user_id == user_id).scalar()
            return int(count or 0)
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message="Hiba a csoportszám lekérdezésekor.", extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})


def GetDashboardSummary(ip: str, user_id: UUID) -> dict[str, Any]:
    """A dashboard KPI kártyáinak adatai. Minden szám ugyanazt a szűrőt használja, mint a mögötte lévő lista
    (`task/panel/all`, `group/calendar/upcoming/all`, `minutes/witness/pending/all`), ezért a szám és a
    kattintásra megnyíló lista mindig egyezik. A jogosulatlan csoportok csendben kimaradnak."""
    now = datetime.datetime.now(datetime.timezone.utc)
    open_tasks, overdue_tasks = AssignedTaskCounts(ip=ip, user_id=user_id)
    upcoming = ListUpcomingOccurrences(
        ip=ip, user_id=user_id, from_utc=now, to_utc=now + datetime.timedelta(days=UPCOMING_EVENTS_DAYS))
    next_event = next((occurrence for occurrence in upcoming if occurrence.start_utc >= now), None)
    pending_witness = ListPendingWitnessMinutesAllGroups(ip=ip, user_id=user_id, page_number=1, load_number=1)
    return {
        "group_count": _group_count(ip, user_id),
        "open_tasks_count": open_tasks,
        "overdue_tasks_count": overdue_tasks,
        "upcoming_events_count": len(upcoming),
        "next_event_at": IsoUtc(next_event.start_utc) if next_event is not None else None,
        "pending_witness_count": pending_witness["total_minutes"],
    }
