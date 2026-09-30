"""Csoportokon átívelő tevékenységfolyam: jogosultság, tartalom, kurzor-lapozás, szűrők."""
import importlib
import uuid

import pytest
from fastapi import HTTPException

from dashboard_world import IP, MINUTES_READ, TASK_READ, World, utc
from models import MeetingMinutesStatus, meeting_minutes_history_model, task_history_model

group_scope = importlib.import_module("services.permissions.group_scope")
activity = importlib.import_module("services.dashboard.activity")

from services.group.utils.get.group_id import GroupID  # noqa: E402
from services.minutes.utils.get.cover import MeetingMinutesIDCorver  # noqa: E402
from services.task.utils.get.cover import TaskIDCorver  # noqa: E402
from services.user.utils.get.user_id_corver import UserID  # noqa: E402

TaskAction = task_history_model.TaskHistoryActionType
MinutesAction = meeting_minutes_history_model.MeetingMinutesHistoryActionType
T0 = utc(2026, 6, 1, 12)
MINUTE = __import__("datetime").timedelta(minutes=1)


@pytest.fixture()
def world(monkeypatch):
    world = World()
    world.patch(monkeypatch, group_scope, activity)
    yield world
    world.dispose()


def _feed(world, **kwargs):
    return activity.ListDashboardActivity(ip=IP, user_id=world.me, **kwargs)


def _types(result) -> list[str]:
    return [item["type"] for item in result["items"]]


@pytest.fixture()
def group_a(world):
    group = world.group("A csoport")
    world.join(group, [TASK_READ, MINUTES_READ])
    return group


def _task(world, group, summary="Feladat"):
    return world.task(group, summary=summary)


def test_item_shape_and_encoded_ids(world, group_a):
    actor = world.user("bela", full_name="Nagy Béla")
    task = _task(world, group_a, "Beadandó")
    world.task_history(task, group_a, TaskAction.STATUS_CHANGED, T0, user_id=actor, old="TODO", new="DONE")

    result = _feed(world)

    assert len(result["items"]) == 1 and result["next_before"] is None
    item = result["items"][0]
    assert item["type"] == "task.status_changed"
    assert item["occurred_at"] == "2026-06-01T12:00:00Z"
    assert (item["old_value"], item["new_value"]) == ("TODO", "DONE")
    assert item["group_name"] == "A csoport" and GroupID().decode(item["group_id"]) == group_a
    assert item["entity"]["type"] == "task" and item["entity"]["title"] == "Beadandó"
    assert item["entity"]["key"].startswith("T-")
    assert TaskIDCorver().decode(item["entity"]["id"]) == task
    assert item["actor"]["fullname"] == "Nagy Béla" and UserID().decode(item["actor"]["user_id"]) == actor


def test_deleted_actor_is_null(world, group_a):
    world.task_history(_task(world, group_a), group_a, TaskAction.CREATED, T0, user_id=None)
    assert _feed(world)["items"][0]["actor"] is None


def test_only_readable_groups_are_included(world, group_a):
    task_only = world.group("Csak task")
    world.join(task_only, [TASK_READ])
    no_permission = world.group("Jog nélkül")
    world.join(no_permission, ["group.file.read"])
    foreign = world.group("Idegen")
    for group in (group_a, task_only, no_permission, foreign):
        world.task_history(_task(world, group), group, TaskAction.CREATED, T0)
        world.minutes_history(
            world.minutes(group), group, MinutesAction.FINALIZED, T0 + MINUTE)

    result = _feed(world)

    assert sorted((item["entity"]["type"], item["group_name"]) for item in result["items"]) == [
        ("minutes", "A csoport"), ("task", "A csoport"), ("task", "Csak task")]


def test_only_milestone_events_of_visible_minutes_are_listed(world, group_a):
    visible = world.minutes(group_a, "Látható")
    world.minutes_history(visible, group_a, MinutesAction.FINALIZED, T0)
    world.minutes_history(visible, group_a, MinutesAction.WITNESS_APPROVED, T0 + MINUTE)
    world.minutes_history(visible, group_a, MinutesAction.FIELD_CHANGED, T0 + 2 * MINUTE)
    world.minutes_history(visible, group_a, MinutesAction.PARTICIPANT_ADDED, T0 + 3 * MINUTE)
    draft = world.minutes(group_a, "Vázlat", status=MeetingMinutesStatus.DRAFT)
    world.minutes_history(draft, group_a, MinutesAction.FINALIZED, T0 + 4 * MINUTE)
    trashed = world.minutes(group_a, "Kukában", deleted_at=T0)
    world.minutes_history(trashed, group_a, MinutesAction.FINALIZED, T0 + 5 * MINUTE)

    result = _feed(world)

    assert _types(result) == ["minutes.witness_approved", "minutes.finalized"]
    assert {item["entity"]["title"] for item in result["items"]} == {"Látható"}
    assert MeetingMinutesIDCorver().decode(result["items"][0]["entity"]["id"]) == visible
    assert result["items"][0]["old_value"] is None and result["items"][0]["new_value"] is None


def test_internal_ids_and_long_texts_are_not_exposed(world, group_a):
    task = _task(world, group_a)
    internal = str(uuid.uuid4())
    world.task_history(task, group_a, TaskAction.ASSIGNEE_CHANGED, T0, old=internal, new=internal)
    world.task_history(task, group_a, TaskAction.SPRINT_CHANGED, T0 + MINUTE, old=internal, new=internal)
    world.task_history(task, group_a, TaskAction.DESCRIPTION_CHANGED, T0 + 2 * MINUTE, old="régi", new="új")
    world.task_history(task, group_a, TaskAction.SUMMARY_CHANGED, T0 + 3 * MINUTE, old="a", new="b" * 300)

    items = {item["type"]: item for item in _feed(world)["items"]}

    for hidden in ("task.assignee_changed", "task.sprint_changed", "task.description_changed"):
        assert (items[hidden]["old_value"], items[hidden]["new_value"]) == (None, None)
    assert items["task.summary_changed"]["old_value"] == "a"
    assert len(items["task.summary_changed"]["new_value"]) == activity.MAX_VALUE_LENGTH + 1


def test_newest_first_across_both_sources(world, group_a):
    task = _task(world, group_a)
    minutes = world.minutes(group_a)
    world.task_history(task, group_a, TaskAction.CREATED, T0)
    world.minutes_history(minutes, group_a, MinutesAction.FINALIZED, T0 + MINUTE)
    world.task_history(task, group_a, TaskAction.STATUS_CHANGED, T0 + 2 * MINUTE)
    world.minutes_history(minutes, group_a, MinutesAction.APPROVED, T0 + 3 * MINUTE)

    assert _types(_feed(world)) == [
        "minutes.approved", "task.status_changed", "minutes.finalized", "task.created"]


def test_cursor_paging_returns_every_entry_exactly_once_even_with_equal_timestamps(world, group_a):
    task = _task(world, group_a)
    minutes = world.minutes(group_a)
    ids = {
        world.task_history(task, group_a, TaskAction.CREATED, T0),
        world.task_history(task, group_a, TaskAction.STATUS_CHANGED, T0),
        world.minutes_history(minutes, group_a, MinutesAction.FINALIZED, T0),
        world.task_history(task, group_a, TaskAction.PRIORITY_CHANGED, T0 + MINUTE),
        world.minutes_history(minutes, group_a, MinutesAction.APPROVED, T0 + MINUTE),
        world.task_history(task, group_a, TaskAction.DUE_AT_CHANGED, T0 + 2 * MINUTE),
        world.task_history(task, group_a, TaskAction.SUMMARY_CHANGED, T0 + 2 * MINUTE),
    }

    seen: list[str] = []
    cursor = None
    for _ in range(10):
        page = _feed(world, before=cursor, load_number=2)
        seen += [(item["type"], item["occurred_at"]) for item in page["items"]]
        cursor = page["next_before"]
        if cursor is None:
            break

    assert cursor is None
    assert len(seen) == len(ids) == len(set(seen))
    assert [stamp for _, stamp in seen] == sorted((stamp for _, stamp in seen), reverse=True)


def test_last_page_has_no_cursor(world, group_a):
    task = _task(world, group_a)
    for index in range(3):
        world.task_history(task, group_a, TaskAction.STATUS_CHANGED, T0 + index * MINUTE)
    first = _feed(world, load_number=3)
    assert len(first["items"]) == 3 and first["next_before"] is None
    assert _feed(world, load_number=2)["next_before"] is not None


def test_filter_by_types(world, group_a):
    task = _task(world, group_a)
    minutes = world.minutes(group_a)
    world.task_history(task, group_a, TaskAction.CREATED, T0)
    world.task_history(task, group_a, TaskAction.STATUS_CHANGED, T0 + MINUTE)
    world.minutes_history(minutes, group_a, MinutesAction.FINALIZED, T0 + 2 * MINUTE)

    assert _types(_feed(world, types=["task"])) == ["task.status_changed", "task.created"]
    assert _types(_feed(world, types=["minutes"])) == ["minutes.finalized"]
    assert _types(_feed(world, types=["task.status_changed", "minutes.finalized"])) == [
        "minutes.finalized", "task.status_changed"]
    assert _types(_feed(world, types=["task.created", "task"])) == ["task.status_changed", "task.created"]
    assert _types(_feed(world, types=["minutes.field_changed"])) == []


def test_filter_by_group(world, group_a):
    other = world.group("B csoport")
    world.join(other, [TASK_READ])
    forbidden = world.group("Tiltott")
    for group in (group_a, other, forbidden):
        world.task_history(_task(world, group), group, TaskAction.CREATED, T0)

    assert [item["group_name"] for item in _feed(world, group_id=GroupID().encode(group_a))["items"]] == ["A csoport"]
    assert _feed(world, group_id=str(forbidden))["items"] == []


@pytest.mark.parametrize("kwargs", [
    {"types": ["email"]}, {"types": ["task.nincs_ilyen"]}, {"before": "%%%"}, {"before": "YWJj"},
    {"group_id": "nem-csoport"}, {"load_number": 0}, {"load_number": 51},
])
def test_invalid_parameters_are_rejected(world, group_a, kwargs):
    with pytest.raises(HTTPException):
        _feed(world, **kwargs)


def test_empty_feed(world):
    assert _feed(world) == {"items": [], "next_before": None}


def test_request_schema_limits():
    from schemas.IN import DashboardActivity

    assert DashboardActivity.model_validate({"Bearer": "t"}).load_number == 20
    with pytest.raises(ValueError):
        DashboardActivity.model_validate({"Bearer": "t", "load_number": 51})
    with pytest.raises(ValueError):
        DashboardActivity.model_validate({"Bearer": "t", "types": ["x"] * 21})
