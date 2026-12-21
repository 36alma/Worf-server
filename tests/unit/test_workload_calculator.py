"""Terhelési pontszám: nemlineáris SP, alfeladat-komplexitás, párhuzamosság, tiltási küszöb."""
import datetime

from models.task.task_model import TaskPriority, TaskStatus
from services.workload import (
    EventLoadInput,
    TaskLoadInput,
    WorkloadLevel,
    can_assign,
    compute_workload,
)

NOW = datetime.datetime(2026, 6, 1, 8, 0, tzinfo=datetime.timezone.utc)


def task(sp, days, status=TaskStatus.TODO, subtasks=0, priority=TaskPriority.MEDIUM):
    due = None if days is None else NOW + datetime.timedelta(days=days)
    return TaskLoadInput(sp, status, priority, due, subtasks)


def score(tasks, events=()):
    return compute_workload(tasks, list(events), NOW).score


def test_empty_is_zero_green():
    r = compute_workload([], [], NOW)
    assert r.score == 0
    assert r.level is WorkloadLevel.GREEN


def test_tiny_task_is_green():
    assert score([task(1, 1)]) < 3.5


def test_old_example_is_orange():
    tasks = [task(8, 4), task(5, 10, TaskStatus.IN_PROGRESS), task(3, 1, TaskStatus.IN_REVIEW)]
    r = compute_workload(tasks, [], NOW)
    assert r.level is WorkloadLevel.ORANGE
    assert 7.0 <= r.score <= 8.5


def test_single_13sp_is_orange():
    r = compute_workload([task(13, 7)], [], NOW)
    assert r.level is WorkloadLevel.ORANGE


def test_single_21sp_is_blocked():
    r = compute_workload([task(21, 7)], [], NOW)
    assert r.level is WorkloadLevel.RED


def test_five_medium_tasks_blocked():
    r = compute_workload([task(5, 7) for _ in range(5)], [], NOW)
    assert r.level is WorkloadLevel.RED
    assert r.score > 8.5


def test_sp_is_superlinear():
    assert score([task(13, 7)]) > 2 * score([task(6, 7)]) * 0.9
    assert score([task(13, 7)]) > score([task(8, 7)]) > score([task(3, 7)])


def test_subtasks_raise_load():
    assert score([task(8, 7, subtasks=6)]) > score([task(8, 7)])


def test_subtask_multiplier_is_capped():
    assert score([task(8, 7, subtasks=50)]) == score([task(8, 7, subtasks=10)])


def test_closer_deadline_is_heavier():
    assert score([task(8, 2)]) > score([task(8, 10)])


def test_overdue_is_heavier_than_due_tomorrow():
    assert score([task(5, -3)]) > score([task(5, 1)])


def test_done_and_missing_sp():
    assert score([task(8, 3, TaskStatus.DONE)]) == 0
    assert score([task(None, 3)]) == score([task(3, 3)])


def test_sp_cap_blunts_typos():
    assert score([task(1000, 7)]) == score([task(34, 7)])


def test_events_add_load_only_if_attended_or_going():
    past = NOW - datetime.timedelta(days=1)
    went = EventLoadInput(past, past + datetime.timedelta(hours=4), attended=True)
    skipped = EventLoadInput(past, past + datetime.timedelta(hours=4), attended=False)
    soon = NOW + datetime.timedelta(days=1)
    going = EventLoadInput(soon, soon + datetime.timedelta(hours=4), rsvp="GOING")
    maybe = EventLoadInput(soon, soon + datetime.timedelta(hours=4), rsvp="MAYBE")
    declined = EventLoadInput(soon, soon + datetime.timedelta(hours=4), rsvp="NOT_GOING")
    base = [task(5, 7)]
    assert score(base, [went]) > score(base)
    assert score(base, [skipped]) == score(base)
    assert score(base, [going]) > score(base, [maybe]) > score(base)
    assert score(base, [declined]) == score(base)


def test_can_assign_gate():
    existing = [task(5, 7) for _ in range(4)]
    ok, after = can_assign(existing, [], task(1, 7), NOW)
    ok2, after2 = can_assign(existing, [], task(13, 3), NOW)
    assert after.score < after2.score
    assert ok2 is False
    assert can_assign([], [], task(3, 7), NOW)[0] is True
