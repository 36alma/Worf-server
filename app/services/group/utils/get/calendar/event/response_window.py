"""Megválaszolható-e még egy eseménymeghívás: a lemondott vagy már elkezdődött eseményre adott válasz értelmetlen
(és a meghívó ezt már nem is látná), ezért ilyenkor a válasz - REST-en és az inboxon át is - elutasított."""
import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from models import group_calendar_event_model
from services.group.utils.get.calendar.upcoming import FALLBACK_TIMEZONE

CLOSED_CANCELLED = "CANCELLED"
CLOSED_STARTED = "STARTED"


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or FALLBACK_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(FALLBACK_TIMEZONE)


def EventStartUtc(db_event: group_calendar_event_model.GroupCalendarEvent) -> datetime.datetime | None:
    """Az esemény kezdete UTC-ben. A `start_at` időzóna nélküli falióra-idő az esemény `timezone`-jában."""
    start_at = db_event.start_at
    if start_at is None:
        return None
    if start_at.tzinfo is not None:
        return start_at.astimezone(datetime.timezone.utc)
    return start_at.replace(tzinfo=_zone(db_event.timezone)).astimezone(datetime.timezone.utc)


def EventResponseClosedReason(
    db_event: group_calendar_event_model.GroupCalendarEvent, now: datetime.datetime | None = None,
) -> str | None:
    """None, ha a meghívás még megválaszolható; különben az ok (`CANCELLED` / `STARTED`)."""
    if db_event.is_cancelled:
        return CLOSED_CANCELLED
    start_utc = EventStartUtc(db_event)
    if start_utc is not None and start_utc <= (now or datetime.datetime.now(datetime.timezone.utc)):
        return CLOSED_STARTED
    return None
