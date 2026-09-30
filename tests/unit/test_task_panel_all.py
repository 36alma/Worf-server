"""Csoportokon átívelő jogosultság-szűrés (group_scope) és a task/panel/all szolgáltatás."""
import datetime
import importlib
import uuid

import pytest
from fastapi import HTTPException

from dashboard_world import IP, TASK_READ, TaskStatus, World, UTC

group_scope = importlib.import_module("services.permissions.group_scope")
panel_all = importlib.import_module("services.task.utils.get.panel_all")

from services.group.utils.get.group_id import GroupID  # noqa: E402

NOW = datetime.datetime.now(UTC)
DAY = datetime.timedelta(days=1)


@pytest.fixture()
def world(monkeypatch):
    world = World()
    world.patch(monkeypatch, group_scope, panel_all)
    monkeypatch.setattr(
        panel_all, "GetAllTaskParameter", lambda ip, task_id: {"id": str(task_id), "summary": "x"})
    yield world
    world.dispose()


def _ids(result) -> list[str]:
    return [task["id"] for task in result["tasks"]]


def _panel(world, **kwargs):
    return panel_all.ListTaskPanelAll(ip=IP, user_id=world.me, **kwargs)


# --- group_scope -----------------------------------------------------------------------------


def _scoped_groups(world, permissions, user_id=None):
    query = group_scope.GroupIdsWithPermissions(user_id or world.me, permissions)
    with world.factory() as session:
        return set(session.execute(query).scalars().all())


def test_group_scope_requires_every_permission(world):
    full, partial, foreign = world.group(), world.group(), world.group()
    world.join(full, ["a", "b"])
    world.join(partial, ["a"])
    assert _scoped_groups(world, ["a", "b"]) == {full}
    assert _scoped_groups(world, ["a"]) == {full, partial}
    assert foreign not in _scoped_groups(world, ["a"])


def test_group_scope_ignores_inactive_users(world):
    inactive = world.user("inactive", active=False)
    group = world.group()
    world.join(group, ["a"], user_id=inactive)
    assert _scoped_groups(world, ["a"], user_id=inactive) == set()


def test_group_scope_rejects_empty_permission_list(world):
    with pytest.raises(ValueError):
        group_scope.GroupIdsWithPermissions(world.me, [])


def test_group_names_by_id_batches_lookup(world):
    first, second = world.group("Első"), world.group("Második")
    assert group_scope.GroupNamesByID(IP, [first, second, first]) == {first: "Első", second: "Második"}
    assert group_scope.GroupNamesByID(IP, []) == {}


# --- task/panel/all --------------------------------------------------------------------------


def test_only_assigned_tasks_from_readable_groups_are_returned(world):
    readable_a, readable_b = world.group("A"), world.group("B")
    no_permission, foreign = world.group("Jog nélkül"), world.group("Idegen")
    world.join(readable_a, [TASK_READ])
    world.join(readable_b, [TASK_READ])
    world.join(no_permission, ["group.file.read"])
    mine_a = world.task(readable_a, assignee=world.me)
    mine_b = world.task(readable_b, assignee=world.me)
    world.task(readable_a, assignee=world.user("other"))
    world.task(no_permission, assignee=world.me)
    world.task(foreign, assignee=world.me)

    result = _panel(world)

    assert set(_ids(result)) == {str(mine_a), str(mine_b)}
    assert result["total_tasks"] == 2
    by_id = {task["id"]: task for task in result["tasks"]}
    assert by_id[str(mine_a)]["group_name"] == "A"
    # A kódolt azonosító hívásonként más (véletlen nonce), ezért dekódolva hasonlítjuk össze.
    assert GroupID().decode(by_id[str(mine_a)]["group_id"]) == readable_a


def test_empty_result_is_a_normal_empty_page_not_an_error(world):
    result = _panel(world)
    assert result == {"tasks": [], "total_tasks": 0, "total_pages": 0, "current_page": 1}


def test_inactive_user_gets_nothing(world):
    inactive = world.user("inactive", active=False)
    group = world.group()
    world.join(group, [TASK_READ], user_id=inactive)
    world.task(group, assignee=inactive)
    result = panel_all.ListTaskPanelAll(ip=IP, user_id=inactive)
    assert result["total_tasks"] == 0


def test_order_is_overdue_first_then_due_date_then_undated(world):
    group = world.group()
    world.join(group, [TASK_READ])
    undated = world.task(group, assignee=world.me)
    future = world.task(group, assignee=world.me, due=NOW + DAY)
    done_in_past = world.task(group, assignee=world.me, due=NOW - 2 * DAY, status=TaskStatus.DONE)
    overdue = world.task(group, assignee=world.me, due=NOW - DAY)
    older_overdue = world.task(group, assignee=world.me, due=NOW - 5 * DAY)

    result = _panel(world)

    # A múltbeli határidejű DONE task NEM "lejárt", ezért nem előzi meg a valódi lejártakat.
    assert _ids(result) == [str(task) for task in (older_overdue, overdue, done_in_past, future, undated)]


def test_exclude_done_and_overdue_only(world):
    group = world.group()
    world.join(group, [TASK_READ])
    overdue = world.task(group, assignee=world.me, due=NOW - DAY)
    world.task(group, assignee=world.me, due=NOW - DAY, status=TaskStatus.DONE)
    future = world.task(group, assignee=world.me, due=NOW + DAY)
    world.task(group, assignee=world.me, status=TaskStatus.DONE)

    assert _panel(world)["total_tasks"] == 4
    assert set(_ids(_panel(world, exclude_done=True))) == {str(overdue), str(future)}
    assert _ids(_panel(world, overdue_only=True)) == [str(overdue)]


def test_archived_tasks_are_hidden_unless_requested(world):
    group = world.group()
    world.join(group, [TASK_READ])
    visible = world.task(group, assignee=world.me)
    archived = world.task(group, assignee=world.me, archived=True)
    assert _ids(_panel(world)) == [str(visible)]
    assert set(_ids(_panel(world, include_archived=True))) == {str(visible), str(archived)}


def test_scope_all_and_reported_by_me(world):
    group = world.group()
    world.join(group, [TASK_READ])
    other = world.user("other")
    assigned = world.task(group, assignee=world.me)
    reported = world.task(group, reporter=world.me, assignee=other)
    strangers = world.task(group, reporter=other, assignee=other)
    assert set(_ids(_panel(world, scope="all"))) == {str(assigned), str(reported), str(strangers)}
    assert _ids(_panel(world, scope="reported_by_me")) == [str(reported)]


def test_pagination_and_out_of_range_page_is_empty(world):
    group = world.group()
    world.join(group, [TASK_READ])
    for index in range(3):
        world.task(group, assignee=world.me, due=NOW + (index + 1) * DAY)

    first = _panel(world, page_number=1, load_number=2)
    second = _panel(world, page_number=2, load_number=2)
    beyond = _panel(world, page_number=3, load_number=2)

    assert (len(first["tasks"]), len(second["tasks"]), len(beyond["tasks"])) == (2, 1, 0)
    assert first["total_tasks"] == 3 and first["total_pages"] == 2
    assert beyond["current_page"] == 3
    assert not set(_ids(first)) & set(_ids(second))


@pytest.mark.parametrize("kwargs", [{"page_number": 0}, {"load_number": 0}, {"load_number": 51}])
def test_invalid_paging_is_rejected(world, kwargs):
    with pytest.raises(HTTPException):
        _panel(world, **kwargs)


def test_assigned_task_counts_match_the_list_totals(world):
    group = world.group()
    world.join(group, [TASK_READ])
    world.task(group, assignee=world.me, due=NOW - DAY)
    world.task(group, assignee=world.me, due=NOW + DAY)
    world.task(group, assignee=world.me)
    world.task(group, assignee=world.me, status=TaskStatus.DONE, due=NOW - DAY)
    world.task(group, assignee=world.me, archived=True, due=NOW - DAY)
    hidden = world.group()
    world.join(hidden, ["group.file.read"])
    world.task(hidden, assignee=world.me, due=NOW - DAY)

    open_count, overdue_count = panel_all.AssignedTaskCounts(ip=IP, user_id=world.me)

    assert (open_count, overdue_count) == (3, 1)
    assert open_count == _panel(world, exclude_done=True)["total_tasks"]
    assert overdue_count == _panel(world, overdue_only=True)["total_tasks"]


def test_task_panel_all_schema_defaults_and_limits():
    from schemas.IN import GetTaskPanelAll

    payload = GetTaskPanelAll.model_validate({"Bearer": "t"})
    assert (payload.scope, payload.page_number, payload.load_number) == ("assigned_to_me", 1, 20)
    with pytest.raises(ValueError):
        GetTaskPanelAll.model_validate({"Bearer": "t", "load_number": 51})
    with pytest.raises(ValueError):
        GetTaskPanelAll.model_validate({"Bearer": "t", "group_id": str(uuid.uuid4())})
