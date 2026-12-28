"""Csoportokon átívelő közelgő események: jogosultság, időzóna, ismétlődés-kibontás, kivételek, lapozás."""
import datetime
import importlib

import pytest
from fastapi import HTTPException

from dashboard_world import CALENDAR_READ, EVENT_READ, IP, World, utc

group_scope = importlib.import_module("services.permissions.group_scope")
upcoming = importlib.import_module("services.group.utils.get.calendar.upcoming")

from services.group.utils.get.group_id import GroupID  # noqa: E402
from utils.isoutc import IsoUtc  # noqa: E402

READ = [CALENDAR_READ, EVENT_READ]
FROM = utc(2026, 6, 1)
TO = utc(2026, 6, 30)
HOUR = datetime.timedelta(hours=1)


def dt(*args: int) -> datetime.datetime:
    """Időzóna nélküli falióra-idő, ahogy az adatbázisban áll."""
    return datetime.datetime(*args)


@pytest.fixture()
def warnings_logged():
    return []


@pytest.fixture()
def world(monkeypatch, warnings_logged):
    world = World()
    world.patch(monkeypatch, group_scope, upcoming)

    class _Logger:
        @staticmethod
        def warning(ip, extra, msg):
            warnings_logged.append(f"{msg} {extra}")

    monkeypatch.setattr(upcoming, "logger", _Logger)
    yield world
    world.dispose()


@pytest.fixture()
def calendar(world):
    group = world.group("Diákönkormányzat")
    world.join(group, READ)
    return world.calendar(group, "DÖK naptár")


def _occurrences(world, from_utc=FROM, to_utc=TO):
    result = upcoming.ListUpcomingOccurrences(ip=IP, user_id=world.me, from_utc=from_utc, to_utc=to_utc)
    return [(item.event["name"], IsoUtc(item.start_utc)) for item in result]


def _starts(world, from_utc=FROM, to_utc=TO):
    return [start for _, start in _occurrences(world, from_utc, to_utc)]


# --- egyszeri események és jogosultság ---------------------------------------------------------


def test_single_events_are_filtered_by_window(world, calendar):
    world.event(calendar, dt(2026, 6, 10, 9), dt(2026, 6, 10, 10), name="Bent")
    world.event(calendar, dt(2026, 5, 20, 9), dt(2026, 5, 20, 10), name="Előtte")
    world.event(calendar, dt(2026, 7, 15, 9), dt(2026, 7, 15, 10), name="Utána")
    world.event(calendar, dt(2026, 5, 31, 23), dt(2026, 6, 1, 2), name="Épp tart")
    world.event(calendar, dt(2026, 5, 31, 22), dt(2026, 6, 1, 0), name="Pont az ablak előtt véget ér")
    world.event(calendar, dt(2026, 6, 11, 9), dt(2026, 6, 11, 10), name="Törölt", is_cancelled=True)

    assert [name for name, _ in _occurrences(world)] == ["Épp tart", "Bent"]


def test_only_groups_with_both_calendar_permissions_are_included(world, calendar):
    only_events = world.group("Csak esemény jog")
    world.join(only_events, [EVENT_READ])
    world.event(world.calendar(only_events), dt(2026, 6, 5, 9), dt(2026, 6, 5, 10), name="Titkos")
    foreign = world.group("Idegen")
    world.event(world.calendar(foreign), dt(2026, 6, 6, 9), dt(2026, 6, 6, 10), name="Idegen esemény")
    world.event(calendar, dt(2026, 6, 7, 9), dt(2026, 6, 7, 10), name="Látható")

    assert [name for name, _ in _occurrences(world)] == ["Látható"]


def test_local_time_is_converted_to_utc_with_daylight_saving(world, calendar):
    world.event(calendar, dt(2026, 6, 10, 9), dt(2026, 6, 10, 10), timezone="Europe/Budapest", name="Nyár")
    world.event(calendar, dt(2026, 1, 13, 9), dt(2026, 1, 13, 10), timezone="Europe/Budapest", name="Tél")

    assert _occurrences(world) == [("Nyár", "2026-06-10T07:00:00Z")]
    assert _occurrences(world, utc(2026, 1, 1), utc(2026, 2, 1)) == [("Tél", "2026-01-13T08:00:00Z")]


def test_unknown_timezone_falls_back_to_budapest(world, calendar, warnings_logged):
    world.event(calendar, dt(2026, 6, 10, 9), dt(2026, 6, 10, 10), timezone="Mars/Base", name="Furcsa")
    assert _starts(world) == ["2026-06-10T07:00:00Z"]
    assert any("Mars/Base" in message for message in warnings_logged)


# --- ismétlődő sorozatok ----------------------------------------------------------------------


def _weekly(world, calendar, start=dt(2026, 6, 1, 18), rrule="FREQ=WEEKLY;BYDAY=MO", timezone="Europe/Budapest", **kwargs):
    return world.event(
        calendar, start, start + HOUR, kind="SERIES", rrule=rrule, timezone=timezone, name="Heti", **kwargs)


def test_weekly_series_is_expanded_into_occurrences(world, calendar):
    _weekly(world, calendar)
    assert _starts(world) == [f"2026-06-{day:02d}T16:00:00Z" for day in (1, 8, 15, 22, 29)]


def test_series_keeps_wall_clock_time_across_daylight_saving_change(world, calendar):
    _weekly(world, calendar, start=dt(2026, 10, 5, 18))
    # 2026-10-25-én vált a közép-európai idő: a 18:00 helyi idő UTC-ben 16:00-ról 17:00-ra tolódik.
    assert _starts(world, utc(2026, 10, 19), utc(2026, 11, 3)) == [
        "2026-10-19T16:00:00Z", "2026-10-26T17:00:00Z", "2026-11-02T17:00:00Z"]


def test_series_that_started_long_ago_still_appears(world, calendar):
    _weekly(world, calendar, start=dt(2025, 1, 6, 18), timezone="UTC")
    assert _starts(world) == [f"2026-06-{day:02d}T18:00:00Z" for day in (1, 8, 15, 22, 29)]


@pytest.mark.parametrize(("rrule", "extra", "expected_days"), [
    ("FREQ=DAILY", {"count_n": 3}, [1, 2, 3]),
    ("FREQ=DAILY", {"until_at": dt(2026, 6, 4)}, [1, 2, 3]),
    ("FREQ=DAILY;COUNT=2", {}, [1, 2]),
    ("RRULE:FREQ=DAILY;UNTIL=20260603T235959Z", {}, [1, 2, 3]),
])
def test_series_limits_from_columns_and_rule_text(world, calendar, rrule, extra, expected_days):
    _weekly(world, calendar, start=dt(2026, 6, 1, 9), rrule=rrule, timezone="UTC", **extra)
    assert _starts(world) == [f"2026-06-{day:02d}T09:00:00Z" for day in expected_days]


def test_count_is_counted_from_series_start_not_from_window(world, calendar):
    _weekly(world, calendar, start=dt(2026, 1, 5, 18), timezone="UTC", count_n=2)
    assert _starts(world) == []


@pytest.mark.parametrize("rrule", ["FREQ=MINUTELY", "FREQ=HOURLY;INTERVAL=2", "FREQ=BOGUS", "nem szabály", "  "])
def test_unsupported_or_invalid_rules_are_skipped_without_error(world, calendar, rrule):
    world.event(calendar, dt(2026, 6, 1, 9), dt(2026, 6, 1, 10), kind="SERIES", rrule=rrule or "x", name="Rossz")
    assert _occurrences(world) == []


def test_daily_series_is_capped_by_the_window(world, calendar):
    _weekly(world, calendar, start=dt(2020, 1, 1, 9), rrule="FREQ=DAILY", timezone="UTC")
    window_end = FROM + datetime.timedelta(days=92)
    assert len(_starts(world, FROM, window_end)) == 92


# --- kivételek ------------------------------------------------------------------------------


def _exception(world, calendar, series_id, original, start=None, end=None, **kwargs):
    return world.event(
        calendar, start, end, kind="EXCEPTION", parent_id=series_id, original_start_at=original,
        timezone="UTC", **kwargs)


def test_exception_moves_or_cancels_a_single_occurrence(world, calendar):
    series = _weekly(world, calendar, timezone="UTC")
    _exception(world, calendar, series, dt(2026, 6, 8, 18), dt(2026, 6, 9, 10), dt(2026, 6, 9, 11), name="Áthelyezett")
    _exception(world, calendar, series, dt(2026, 6, 15, 18), is_cancelled=True, name="Törölt alkalom")

    assert _occurrences(world) == [
        ("Heti", "2026-06-01T18:00:00Z"),
        ("Áthelyezett", "2026-06-09T10:00:00Z"),
        ("Heti", "2026-06-22T18:00:00Z"),
        ("Heti", "2026-06-29T18:00:00Z"),
    ]


def test_moved_exception_is_found_even_if_its_original_slot_is_outside_the_window(world, calendar):
    series = _weekly(world, calendar, timezone="UTC")
    _exception(world, calendar, series, dt(2026, 6, 8, 18), dt(2026, 6, 9, 10), dt(2026, 6, 9, 11), name="Áthelyezett")
    assert _occurrences(world, utc(2026, 6, 9), utc(2026, 6, 12)) == [("Áthelyezett", "2026-06-09T10:00:00Z")]


def test_exception_without_own_time_keeps_original_slot_and_duration(world, calendar):
    series = _weekly(world, calendar, timezone="UTC")
    exception = _exception(world, calendar, series, dt(2026, 6, 22, 18), name="Átnevezett")
    result = upcoming.ListUpcomingOccurrences(ip=IP, user_id=world.me, from_utc=FROM, to_utc=TO)
    renamed = [item for item in result if item.event["group_calendar_event_id"] == str(exception)]
    assert len(renamed) == 1
    assert (IsoUtc(renamed[0].start_utc), IsoUtc(renamed[0].end_utc)) == ("2026-06-22T18:00:00Z", "2026-06-22T19:00:00Z")
    assert [name for name, _ in _occurrences(world)].count("Heti") == 4


# --- időablak és lapozás ----------------------------------------------------------------------


def test_default_window_is_now_plus_14_days():
    now = utc(2026, 6, 1, 12)
    assert upcoming.ResolveUpcomingWindow(IP, None, None, now=now) == (now, now + datetime.timedelta(days=14))
    start = utc(2026, 7, 1)
    assert upcoming.ResolveUpcomingWindow(IP, start, None, now=now)[1] == start + datetime.timedelta(days=14)


def test_naive_window_values_count_as_utc():
    assert upcoming.ResolveUpcomingWindow(IP, dt(2026, 6, 1), dt(2026, 6, 2)) == (utc(2026, 6, 1), utc(2026, 6, 2))


def test_invalid_windows_are_rejected():
    with pytest.raises(HTTPException):
        upcoming.ResolveUpcomingWindow(IP, utc(2026, 6, 2), utc(2026, 6, 1))
    with pytest.raises(HTTPException):
        upcoming.ResolveUpcomingWindow(IP, utc(2026, 1, 1), utc(2026, 6, 1))


def test_page_contains_group_and_occurrence_fields(world, calendar):
    for day in range(1, 6):
        world.event(calendar, dt(2026, 6, day, 9), dt(2026, 6, day, 10), name=f"Esemény {day}")

    first = upcoming.PageUpcomingEvents(IP, world.me, FROM, TO, page_number=1, load_number=2)
    last = upcoming.PageUpcomingEvents(IP, world.me, FROM, TO, page_number=3, load_number=2)

    assert first["total_events"] == 5 and first["total_pages"] == 3 and first["current_page"] == 1
    assert [event["name"] for event in first["events"]] == ["Esemény 1", "Esemény 2"]
    assert [event["name"] for event in last["events"]] == ["Esemény 5"]
    item = first["events"][0]
    assert item["group_name"] == "Diákönkormányzat" and item["calendar_name"] == "DÖK naptár"
    assert item["group_calendar_id"] == str(calendar) and item["kind"] == "SINGLE"
    assert item["occurrence_start_at"] == "2026-06-01T09:00:00Z" and item["occurrence_end_at"] == "2026-06-01T10:00:00Z"
    assert item["start_at"] == "2026-06-01T09:00:00"  # a meglévő alak érintetlen: naiv helyi idő
    assert GroupID().decode(item["group_id"]) is not None


def test_page_without_events_is_empty_not_an_error(world, calendar):
    assert upcoming.PageUpcomingEvents(IP, world.me, FROM, TO) == {
        "events": [], "total_events": 0, "total_pages": 0, "current_page": 1}


@pytest.mark.parametrize("kwargs", [{"page_number": 0}, {"load_number": 0}, {"load_number": 101}])
def test_invalid_paging_is_rejected(world, kwargs):
    with pytest.raises(HTTPException):
        upcoming.PageUpcomingEvents(IP, world.me, FROM, TO, **kwargs)


def test_request_schema_uses_from_and_to_aliases():
    from schemas.IN import GetUpcomingCalendarEventsAll

    payload = GetUpcomingCalendarEventsAll.model_validate(
        {"Bearer": "t", "from": "2026-06-01T00:00:00Z", "to": "2026-06-08T00:00:00Z"})
    assert payload.from_at == FROM and payload.to_at == utc(2026, 6, 8)
    assert GetUpcomingCalendarEventsAll.model_validate({"Bearer": "t"}).from_at is None
