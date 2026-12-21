"""Felhasználói terhelési pontszám (0–10) számítása.

Tiszta függvények: nincs DB- vagy hálózati hozzáférés, a hívó adja át a már
kiválogatott bemeneteket (a felhasználóhoz rendelt, nyitott feladatok és az
előre kibontott események). A pontszámot a rendszer számolja, a felhasználó
nem módosíthatja.

Modell:
    e_i   = sp_i^alpha · s_i · p_i · kappa_i           (feladat effektív terhe)
    demand_d = Σ e_i / r_i  (a határidőig tartó napokra elosztva)
    T     = (w_mean·átlag + w_peak·csúcs) / C
    λ     = wT·T + wE·E + wN·N
    Score = 10 · (1 − e^(−k·λ))
"""
from __future__ import annotations

import datetime
import math
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from models.task.task_model import TaskPriority, TaskStatus


@dataclass(frozen=True)
class WorkloadParams:
    """Hangolható paraméterek (diákokra szigorítva)."""

    horizon_days: int = 14
    capacity_per_day: float = 3.0          # C: effektív egység / nap
    sp_exponent: float = 1.3               # nemlineáris erőfeszítés
    sp_default: int = 3                    # hiányzó story point
    sp_cap: int = 34                       # elírások ellen
    no_due_weight: float = 0.5
    overdue_penalty_per_day: float = 0.25
    overdue_penalty_max_days: int = 4
    subtask_kappa_step: float = 0.08
    subtask_kappa_max: float = 1.8
    mean_weight: float = 0.4
    peak_weight: float = 0.6
    concurrency_free_tasks: int = 2        # eddig nem büntet
    concurrency_span: float = 3.0
    weekly_hours_capacity: float = 40.0
    event_half_life_days: float = 7.0
    event_maybe_weight: float = 0.5
    event_max: float = 1.5
    weight_tasks: float = 0.60
    weight_events: float = 0.25
    weight_concurrency: float = 0.15
    score_steepness: float = 2.0
    green_max: float = 3.5
    yellow_max: float = 6.0
    block_above: float = 8.5               # efölött tiltott a hozzárendelés


DEFAULT_PARAMS = WorkloadParams()

_STATUS_REMAINING: dict[TaskStatus, float] = {
    TaskStatus.TODO: 1.0,
    TaskStatus.IN_PROGRESS: 0.6,
    TaskStatus.IN_REVIEW: 0.2,
    TaskStatus.BLOCKED: 1.0,
}

_PRIORITY_FACTOR: dict[TaskPriority, float] = {
    TaskPriority.LOWEST: 0.8,
    TaskPriority.LOW: 0.9,
    TaskPriority.MEDIUM: 1.0,
    TaskPriority.HIGH: 1.15,
    TaskPriority.HIGHEST: 1.3,
}


class WorkloadLevel(Enum):
    GREEN = "GREEN"      # bőven bírja
    YELLOW = "YELLOW"    # feszes
    ORANGE = "ORANGE"    # már alig bírja: figyelmeztetés
    RED = "RED"          # tiltott hozzárendelés


@dataclass(frozen=True)
class TaskLoadInput:
    story_points: int | None
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime.datetime | None
    open_subtasks: int = 0


@dataclass(frozen=True)
class EventLoadInput:
    start_at: datetime.datetime
    end_at: datetime.datetime
    rsvp: str | None = None          # GOING / MAYBE / NOT_GOING
    attended: bool | None = None     # múltbeli eseménynél a tényleges részvétel


@dataclass(frozen=True)
class WorkloadResult:
    score: float
    level: WorkloadLevel
    task_load: float
    event_load: float
    concurrency_load: float
    lambda_total: float


def level_for(score: float, params: WorkloadParams = DEFAULT_PARAMS) -> WorkloadLevel:
    if score <= params.green_max:
        return WorkloadLevel.GREEN
    if score <= params.yellow_max:
        return WorkloadLevel.YELLOW
    if score <= params.block_above:
        return WorkloadLevel.ORANGE
    return WorkloadLevel.RED


def _aware(value: datetime.datetime, ref: datetime.datetime) -> datetime.datetime:
    """Az sqlite naiv időt ad vissza; a referencia időzónájához igazítjuk."""
    if value.tzinfo is None and ref.tzinfo is not None:
        return value.replace(tzinfo=ref.tzinfo)
    if value.tzinfo is not None and ref.tzinfo is None:
        return value.replace(tzinfo=None)
    return value


def _task_effort(task: TaskLoadInput, p: WorkloadParams) -> float:
    sp = task.story_points if task.story_points and task.story_points > 0 else p.sp_default
    sp = min(sp, p.sp_cap)
    kappa = min(p.subtask_kappa_max, 1.0 + p.subtask_kappa_step * max(0, task.open_subtasks))
    return float(
        (sp ** p.sp_exponent)
        * _STATUS_REMAINING[task.status]
        * _PRIORITY_FACTOR[task.priority]
        * kappa
    )


def _task_load(tasks: Sequence[TaskLoadInput], now: datetime.datetime, p: WorkloadParams) -> float:
    horizon = p.horizon_days
    demand = [0.0] * horizon
    for task in tasks:
        if task.status not in _STATUS_REMAINING:
            continue  # DONE
        effort = _task_effort(task, p)
        if task.due_at is None:
            effort *= p.no_due_weight
            span = horizon
        else:
            delta = (_aware(task.due_at, now) - now).total_seconds() / 86400.0
            if delta <= 0:
                late = min(-delta, float(p.overdue_penalty_max_days))
                effort *= 1.0 + p.overdue_penalty_per_day * late
                span = 1
            else:
                span = max(1, min(horizon, math.ceil(delta)))
        per_day = effort / span
        for day in range(span):
            demand[day] += per_day
    mean = sum(demand) / horizon
    peak = max(demand)
    return float((p.mean_weight * mean + p.peak_weight * peak) / p.capacity_per_day)


def _event_load(events: Sequence[EventLoadInput], now: datetime.datetime, p: WorkloadParams) -> float:
    horizon = datetime.timedelta(days=p.horizon_days)
    weighted_hours = 0.0
    for ev in events:
        start = _aware(ev.start_at, now)
        end = _aware(ev.end_at, now)
        hours = max(0.0, (end - start).total_seconds() / 3600.0)
        if start >= now:
            if start > now + horizon:
                continue
            if ev.rsvp == "GOING":
                weight = 1.0
            elif ev.rsvp == "MAYBE":
                weight = p.event_maybe_weight
            else:
                continue
        else:
            age = (now - start).total_seconds() / 86400.0
            if age > p.horizon_days or not ev.attended:
                continue
            weight = 0.5 ** (age / p.event_half_life_days)
        weighted_hours += hours * weight
    weeks = p.horizon_days / 7.0
    return min(p.event_max, weighted_hours / (weeks * p.weekly_hours_capacity))


def _concurrency_load(task_count: int, p: WorkloadParams) -> float:
    return max(0, task_count - p.concurrency_free_tasks) / p.concurrency_span


def compute_workload(
    tasks: Sequence[TaskLoadInput],
    events: Sequence[EventLoadInput],
    now: datetime.datetime,
    params: WorkloadParams = DEFAULT_PARAMS,
) -> WorkloadResult:
    open_tasks = [t for t in tasks if t.status in _STATUS_REMAINING]
    t_load = _task_load(open_tasks, now, params)
    e_load = _event_load(events, now, params)
    n_load = _concurrency_load(len(open_tasks), params)
    lam = (
        params.weight_tasks * t_load
        + params.weight_events * e_load
        + params.weight_concurrency * n_load
    )
    score = 10.0 * (1.0 - math.exp(-params.score_steepness * lam))
    return WorkloadResult(
        score=round(score, 2),
        level=level_for(score, params),
        task_load=round(t_load, 4),
        event_load=round(e_load, 4),
        concurrency_load=round(n_load, 4),
        lambda_total=round(lam, 4),
    )


def can_assign(
    tasks: Sequence[TaskLoadInput],
    events: Sequence[EventLoadInput],
    new_task: TaskLoadInput,
    now: datetime.datetime,
    params: WorkloadParams = DEFAULT_PARAMS,
) -> tuple[bool, WorkloadResult]:
    """What-if: a hozzárendelés utáni pontszám alapján dönt (False = tiltott)."""
    after = compute_workload([*tasks, new_task], events, now, params)
    return after.score <= params.block_above, after
