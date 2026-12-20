"""Csoportokon átívelő, kibontott (az ismétlődéseket előfordulásokra bontó) közelgő események.

Időkezelés: a `group_calendar_event` idő-oszlopai időzóna nélküliek, és az esemény `timezone` mezőjében
értelmezett falióra-időt tartalmaznak (lásd `CreateGroupCalendarEvent` példája). Az ismétlődést helyi
falióra-időben bontjuk ki (így a "hetente 18:00" a nyári/téli időszámítás váltásán is 18:00 marad), és
csak az egyes előfordulásokat konvertáljuk UTC-re."""
import datetime
import math
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrule, rrulebase, rrulestr
from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm.query import RowReturningQuery

from core import DatabaseError, ValidationError, logger
from db.session import SessionLocal
from models import group_calendar_event_model, group_calendar_model
from services.group.utils.get.calendar.event.serialize import serialize_group_calendar_event
from services.group.utils.get.group_id import GroupID
from services.permissions.group_scope import GroupIdsWithPermissions, GroupNamesByID
from utils.isoutc import IsoUtc

EVENT_READ_PERMISSIONS: tuple[str, ...] = ("group.calendar.read", "group.calendar.event.read")
DEFAULT_WINDOW = datetime.timedelta(days=14)
MAX_WINDOW = datetime.timedelta(days=92)
MAX_OCCURRENCES_PER_SERIES = 200
MAX_OCCURRENCES_TOTAL = 1000
# A naiv (helyi) idő és az UTC között legfeljebb ennyi lehet az eltérés (UTC-12 ... UTC+14): az SQL
# előszűrést ennyivel szélesítjük, a pontos szűrés az UTC-re konvertált értéken, Pythonban történik.
TIMEZONE_SLACK = datetime.timedelta(hours=14)
FALLBACK_TIMEZONE = "Europe/Budapest"
# Az ennél sűrűbb szabályok egy 3 hónapos ablakban is ezreket generálnának: nem bontjuk ki őket.
UNSUPPORTED_FREQUENCIES = frozenset({"SECONDLY", "MINUTELY", "HOURLY"})

_FREQ_PATTERN = re.compile(r"FREQ=(\w+)", re.IGNORECASE)
# A naiv (helyi) DTSTART mellett a `...Z` UNTIL értéket a dateutil elutasítaná.
_UNTIL_UTC_PATTERN = re.compile(r"(UNTIL=\d{8}(?:T\d{6})?)Z", re.IGNORECASE)

Event = group_calendar_event_model.GroupCalendarEvent
Calendar = group_calendar_model.GroupCalendar


@dataclass(frozen=True)
class Occurrence:
    start_utc: datetime.datetime
    end_utc: datetime.datetime
    group_id: UUID
    calendar_name: str
    event: dict[str, object]

    def sort_key(self) -> tuple[datetime.datetime, datetime.datetime, str]:
        return self.start_utc, self.end_utc, str(self.event["group_calendar_event_id"])


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or FALLBACK_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning(False, {"item_name": str(name)}, f"Ismeretlen esemény időzóna, a {FALLBACK_TIMEZONE}-t használjuk.")
        return ZoneInfo(FALLBACK_TIMEZONE)


def _local_to_utc(value: datetime.datetime, zone: ZoneInfo) -> datetime.datetime:
    if value.tzinfo is not None:
        return _as_utc(value)
    return value.replace(tzinfo=zone).astimezone(datetime.timezone.utc)


def _overlaps(
    start_utc: datetime.datetime, end_utc: datetime.datetime,
    from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> bool:
    """Az esemény (félig nyitott) intervalluma átfed az ablakkal; a nulla hosszú esemény a kezdőpontjával."""
    return start_utc < to_utc and (end_utc > from_utc or start_utc >= from_utc)


def ResolveUpcomingWindow(
    ip: str, from_at: datetime.datetime | None, to_at: datetime.datetime | None,
    now: datetime.datetime | None = None,
) -> tuple[datetime.datetime, datetime.datetime]:
    """`from` alapértéke: most; `to` alapértéke: `from` + 14 nap. Az ablak legfeljebb 92 nap lehet."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    from_utc = _as_utc(from_at) if from_at is not None else now
    to_utc = _as_utc(to_at) if to_at is not None else from_utc + DEFAULT_WINDOW
    if to_utc <= from_utc:
        raise ValidationError(ip=ip, message="A `to` értéknek a `from` után kell lennie.", extra={})
    if to_utc - from_utc > MAX_WINDOW:
        raise ValidationError(
            ip=ip, message=f"Az időablak legfeljebb {MAX_WINDOW.days} napos lehet.", extra={})
    return from_utc, to_utc


def _build_rule(series: Event) -> rrulebase | None:
    """A sorozat szabálya a helyi (naiv) DTSTART-tal, vagy None, ha nem használható."""
    if series.start_at is None or not series.rrule or not series.rrule.strip():
        return None
    text = series.rrule.strip()
    frequency = _FREQ_PATTERN.search(text)
    if frequency is None or frequency.group(1).upper() in UNSUPPORTED_FREQUENCIES:
        return None
    try:
        rule = rrulestr(_UNTIL_UTC_PATTERN.sub(r"\1", text), dtstart=series.start_at)
        if isinstance(rule, rrule):
            overrides: dict[str, Any] = {}
            if series.until_at is not None:
                overrides["until"] = series.until_at
            if series.count_n is not None:
                overrides["count"] = series.count_n
            if overrides:
                rule = rule.replace(**overrides)
        return rule
    except (ValueError, TypeError):
        logger.warning(False, {"series_id": str(series.id)}, "Érvénytelen rrule, az esemény kimarad.")
        return None


def _series_duration(series: Event) -> datetime.timedelta:
    if series.start_at is None or series.end_at is None:
        return datetime.timedelta(0)
    return max(series.end_at - series.start_at, datetime.timedelta(0))


def _single_occurrence(
    event: Event, from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> tuple[datetime.datetime, datetime.datetime] | None:
    if event.start_at is None:
        return None
    zone = _zone(event.timezone)
    start_utc = _local_to_utc(event.start_at, zone)
    end_utc = _local_to_utc(event.end_at, zone) if event.end_at is not None else start_utc
    return (start_utc, end_utc) if _overlaps(start_utc, end_utc, from_utc, to_utc) else None


def _series_occurrences(
    series: Event, overridden: set[datetime.datetime],
    from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> list[tuple[datetime.datetime, datetime.datetime]]:
    """A sorozat ablakba eső előfordulásai; a kivétellel felülírt (vagy törölt) eredeti időpontok
    (`overridden`) kimaradnak, azokat az EXCEPTION sorok adják."""
    rule = _build_rule(series)
    if rule is None:
        return []
    zone = _zone(series.timezone)
    duration = _series_duration(series)
    after_local = from_utc.astimezone(zone).replace(tzinfo=None) - duration
    found: list[tuple[datetime.datetime, datetime.datetime]] = []
    for local_start in rule.xafter(after_local, count=MAX_OCCURRENCES_PER_SERIES, inc=True):
        start_utc = _local_to_utc(local_start, zone)
        if start_utc >= to_utc:
            break
        if local_start.replace(microsecond=0) in overridden:
            continue
        end_utc = _local_to_utc(local_start + duration, zone)
        if _overlaps(start_utc, end_utc, from_utc, to_utc):
            found.append((start_utc, end_utc))
    return found


def _exception_occurrence(
    exception: Event, series: Event, from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> tuple[datetime.datetime, datetime.datetime] | None:
    """A kivétel tényleges időpontja: a saját `start_at`/`end_at`, hiányában az eredeti időpont."""
    if exception.is_cancelled:
        return None
    start_local = exception.start_at or exception.original_start_at
    if start_local is None:
        return None
    zone = _zone(exception.timezone)
    end_local = exception.end_at or (start_local + _series_duration(series))
    start_utc = _local_to_utc(start_local, zone)
    end_utc = _local_to_utc(end_local, zone)
    return (start_utc, end_utc) if _overlaps(start_utc, end_utc, from_utc, to_utc) else None


def _candidate_query(Session: OrmSession, eligible_groups: Any) -> RowReturningQuery[tuple[Event, UUID, str]]:
    return (
        Session.query(Event, Calendar.group_id, Calendar.calendar_name)
        .join(Calendar, Calendar.id == Event.calendar_id)
        .filter(Calendar.group_id.in_(eligible_groups))
    )


def _occurrence(
    event: Event, group_id: UUID, calendar_name: str,
    window: tuple[datetime.datetime, datetime.datetime],
) -> Occurrence:
    return Occurrence(
        start_utc=window[0], end_utc=window[1], group_id=group_id, calendar_name=calendar_name,
        event=serialize_group_calendar_event(event))


def _collect_singles(
    active: Any, from_utc: datetime.datetime, to_utc: datetime.datetime, naive_from: datetime.datetime,
) -> list[Occurrence]:
    occurrences: list[Occurrence] = []
    rows = active.filter(
        Event.kind == "SINGLE", func.coalesce(Event.end_at, Event.start_at) > naive_from).all()
    for event, group_id, calendar_name in rows:
        window = _single_occurrence(event, from_utc, to_utc)
        if window is not None:
            occurrences.append(_occurrence(event, group_id, calendar_name, window))
    return occurrences


def _overridden_originals(exception_rows: list[Any]) -> dict[UUID, set[datetime.datetime]]:
    """Sorozatonként azok az eredeti időpontok, amelyeket valamely kivétel (áthelyezés vagy törlés) felülír."""
    overridden: dict[UUID, set[datetime.datetime]] = {}
    for exception, _, _ in exception_rows:
        if exception.parent_id is not None and exception.original_start_at is not None:
            overridden.setdefault(exception.parent_id, set()).add(
                exception.original_start_at.replace(microsecond=0))
    return overridden


def _collect_series(
    Session: OrmSession, eligible_groups: Any, active: Any,
    from_utc: datetime.datetime, to_utc: datetime.datetime, naive_from: datetime.datetime,
) -> list[Occurrence]:
    series_rows = active.filter(
        Event.kind == "SERIES", or_(Event.until_at.is_(None), Event.until_at > naive_from)).all()
    if not series_rows:
        return []
    series_by_id = {row[0].id: row for row in series_rows}
    # A kivételeket az ablaktól függetlenül kérjük le: egy áthelyezett előfordulás az ablakon kívüli
    # eredeti időpontról is beeshet az ablakba; a törölt (is_cancelled) kivétel pedig az eredetit szünteti meg.
    exception_rows = _candidate_query(Session, eligible_groups).filter(
        Event.kind == "EXCEPTION", Event.parent_id.in_(list(series_by_id))).all()
    overridden = _overridden_originals(exception_rows)

    occurrences: list[Occurrence] = []
    for series, group_id, calendar_name in series_by_id.values():
        for window in _series_occurrences(series, overridden.get(series.id, set()), from_utc, to_utc):
            occurrences.append(_occurrence(series, group_id, calendar_name, window))
    for exception, group_id, calendar_name in exception_rows:
        parent = series_by_id.get(exception.parent_id)
        moved = _exception_occurrence(exception, parent[0], from_utc, to_utc) if parent else None
        if moved is not None:
            occurrences.append(_occurrence(exception, group_id, calendar_name, moved))
    return occurrences


def _collect(
    Session: OrmSession, user_id: UUID, from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> list[Occurrence]:
    eligible_groups = GroupIdsWithPermissions(user_id, EVENT_READ_PERMISSIONS)
    naive_from = from_utc.replace(tzinfo=None) - TIMEZONE_SLACK
    naive_to = to_utc.replace(tzinfo=None) + TIMEZONE_SLACK
    active = _candidate_query(Session, eligible_groups).filter(
        Event.is_cancelled.is_(False), Event.start_at.is_not(None), Event.start_at < naive_to)
    return [
        *_collect_singles(active, from_utc, to_utc, naive_from),
        *_collect_series(Session, eligible_groups, active, from_utc, to_utc, naive_from),
    ]


def ListUpcomingOccurrences(
    ip: str, user_id: UUID, from_utc: datetime.datetime, to_utc: datetime.datetime,
) -> list[Occurrence]:
    """A hívó összes csoportjának (ahol `group.calendar.read` és `group.calendar.event.read` joga van)
    ablakba eső előfordulásai kezdés szerint rendezve, legfeljebb `MAX_OCCURRENCES_TOTAL` darab."""
    try:
        with SessionLocal() as Session:
            occurrences = _collect(Session, user_id, from_utc, to_utc)
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a közelgő események lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
    occurrences.sort(key=Occurrence.sort_key)
    return occurrences[:MAX_OCCURRENCES_TOTAL]


def _render(ip: str, occurrences: list[Occurrence]) -> list[dict[str, Any]]:
    names = GroupNamesByID(ip=ip, group_ids=[occurrence.group_id for occurrence in occurrences])
    group_cover = GroupID()
    return [
        {
            **occurrence.event,
            "group_id": group_cover.encode(occurrence.group_id),
            "group_name": names.get(occurrence.group_id),
            "calendar_name": occurrence.calendar_name,
            "occurrence_start_at": IsoUtc(occurrence.start_utc),
            "occurrence_end_at": IsoUtc(occurrence.end_utc),
        }
        for occurrence in occurrences
    ]


def PageUpcomingEvents(
    ip: str, user_id: UUID, from_utc: datetime.datetime, to_utc: datetime.datetime,
    page_number: int = 1, load_number: int = 20,
) -> dict[str, Any]:
    if page_number <= 0:
        raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
    if not 1 <= load_number <= 100:
        raise ValidationError(ip=ip, message="A betöltési méret 1 és 100 között kell legyen.", extra={})
    occurrences = ListUpcomingOccurrences(ip=ip, user_id=user_id, from_utc=from_utc, to_utc=to_utc)
    offset = (page_number - 1) * load_number
    return {
        "events": _render(ip, occurrences[offset:offset + load_number]),
        "total_events": len(occurrences),
        "total_pages": math.ceil(len(occurrences) / load_number) if occurrences else 0,
        "current_page": page_number,
    }
