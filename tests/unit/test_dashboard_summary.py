"""A dashboard KPI összesítő: minden szám egyezik a mögötte lévő lista végpont találatszámával."""
import datetime
import importlib

import pytest

from dashboard_world import (
    CALENDAR_READ, EVENT_READ, IP, MINUTES_APPROVE, MINUTES_READ, TASK_READ, TaskStatus, UTC, World,
)

group_scope = importlib.import_module("services.permissions.group_scope")
panel_all = importlib.import_module("services.task.utils.get.panel_all")
upcoming = importlib.import_module("services.group.utils.get.calendar.upcoming")
pending_witness = importlib.import_module("services.minutes.utils.get.pending_witness")
summary = importlib.import_module("services.dashboard.summary")

from utils.isoutc import IsoUtc  # noqa: E402

DAY = datetime.timedelta(days=1)


def _naive(value: datetime.datetime) -> datetime.datetime:
    return value.replace(tzinfo=None, microsecond=0)


@pytest.fixture()
def world(monkeypatch):
    world = World()
    world.patch(monkeypatch, group_scope, panel_all, upcoming, pending_witness, summary)
    monkeypatch.setattr(panel_all, "GetAllTaskParameter", lambda ip, task_id: {"id": str(task_id)})
    yield world
    world.dispose()


def test_summary_of_a_user_without_groups_is_all_zero(world):
    assert summary.GetDashboardSummary(IP, world.me) == {
        "group_count": 0, "open_tasks_count": 0, "overdue_tasks_count": 0,
        "upcoming_events_count": 0, "next_event_at": None, "pending_witness_count": 0,
    }


def test_summary_counts_match_the_underlying_lists(world):
    now = datetime.datetime.now(UTC)
    group = world.group("Csoport")
    world.join(group, [TASK_READ, CALENDAR_READ, EVENT_READ, MINUTES_READ, MINUTES_APPROVE])
    # Csak tag, jogok nélkül: számít a group_count-ban, de semmi másban.
    world.join(world.group("Jog nélkül"), ["group.file.read"])

    world.task(group, assignee=world.me, due=now - DAY)
    world.task(group, assignee=world.me, due=now + DAY)
    world.task(group, assignee=world.me, status=TaskStatus.DONE, due=now - DAY)
    world.task(group, assignee=world.user("other"), due=now - DAY)

    calendar = world.calendar(group)
    soon = _naive(now + 2 * DAY)
    world.event(calendar, soon, soon + datetime.timedelta(hours=1), name="Hamarosan")
    later = _naive(now + 3 * DAY)
    world.event(calendar, later, later + datetime.timedelta(hours=1), name="Utána")
    far = _naive(now + 20 * DAY)
    world.event(calendar, far, far + datetime.timedelta(hours=1), name="Messze")
    world.event(calendar, _naive(now - 2 * DAY), _naive(now - 2 * DAY + datetime.timedelta(hours=1)), name="Elmúlt")

    world.pending_witness(world.minutes(group, status=pending_witness.MeetingMinutesStatus.PENDING_APPROVAL))

    result = summary.GetDashboardSummary(IP, world.me)

    assert result["group_count"] == 2
    assert result["open_tasks_count"] == 2 and result["overdue_tasks_count"] == 1
    assert result["upcoming_events_count"] == 2
    assert result["next_event_at"] == IsoUtc(soon)
    assert result["pending_witness_count"] == 1
    # A szám ugyanaz, mint amit a kattintásra megnyíló lista mutat.
    assert result["open_tasks_count"] == panel_all.ListTaskPanelAll(
        ip=IP, user_id=world.me, exclude_done=True, load_number=1)["total_tasks"]
    assert result["overdue_tasks_count"] == panel_all.ListTaskPanelAll(
        ip=IP, user_id=world.me, overdue_only=True, load_number=1)["total_tasks"]


def test_next_event_ignores_ongoing_events_but_counts_them_as_upcoming(world):
    now = datetime.datetime.now(UTC)
    group = world.group()
    world.join(group, [CALENDAR_READ, EVENT_READ])
    calendar = world.calendar(group)
    world.event(calendar, _naive(now - datetime.timedelta(hours=1)), _naive(now + datetime.timedelta(hours=1)), name="Épp tart")

    result = summary.GetDashboardSummary(IP, world.me)

    assert result["upcoming_events_count"] == 1
    assert result["next_event_at"] is None
