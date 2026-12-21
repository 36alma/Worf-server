import datetime
import math
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ColumnElement, and_, case, func
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import task_model
from services.group.utils.get.group_id import GroupID
from services.permissions.group_scope import GroupIdsWithPermissions, GroupNamesByID
from services.task.utils.get.all import GetAllTaskParameter

TASK_READ_PERMISSIONS: tuple[str, ...] = ("group.task.read",)
MAX_LOAD_NUMBER = 50

TaskRow = task_model.Task
Scope = Literal["all", "assigned_to_me", "reported_by_me"]


def _overdue_condition(now: datetime.datetime) -> ColumnElement[bool]:
    """Lejárt: van határideje, az a múltban van, és a task nincs DONE állapotban."""
    return and_(
        TaskRow.due_at.is_not(None),
        TaskRow.due_at < now,
        TaskRow.status != task_model.TaskStatus.DONE,
    )


def TaskPanelAllFilters(
    user_id: UUID,
    scope: Scope = "assigned_to_me",
    include_archived: bool = False,
    exclude_done: bool = False,
    overdue_only: bool = False,
    now: datetime.datetime | None = None,
) -> list[ColumnElement[bool]]:
    """A `task/panel/all` és a dashboard összesítő KÖZÖS szűrője, hogy a KPI-szám és a mögötte lévő
    szűrt lista mindig egyezzen. A jogosultság (`group.task.read`) a szűrő része."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    filters: list[ColumnElement[bool]] = [
        TaskRow.group_id.in_(GroupIdsWithPermissions(user_id, TASK_READ_PERMISSIONS)),
    ]
    if scope == "assigned_to_me":
        filters.append(TaskRow.assignee_id == user_id)
    elif scope == "reported_by_me":
        filters.append(TaskRow.reporter_id == user_id)
    if not include_archived:
        filters.append(TaskRow.is_archived.is_(False))
    if overdue_only:
        filters.append(_overdue_condition(now))
    elif exclude_done:
        filters.append(TaskRow.status != task_model.TaskStatus.DONE)
    return filters


def ListTaskPanelAll(
    ip: str,
    user_id: UUID,
    page_number: int = 1,
    load_number: int = 20,
    scope: Scope = "assigned_to_me",
    include_archived: bool = False,
    exclude_done: bool = False,
    overdue_only: bool = False,
) -> dict[str, Any]:
    """Csoportokon átívelő task-lista: lejárt (nem DONE) elöl, utána `due_at` növekvő (NULL a végén),
    végül a legfrissebben létrehozott. Nincs találat esetén is 200 és üres lista (a csoportonkénti
    `/panel`-lel ellentétben nem RecordNotFound)."""
    if page_number <= 0:
        raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
    if not 1 <= load_number <= MAX_LOAD_NUMBER:
        raise ValidationError(
            ip=ip, message=f"A betöltési méret 1 és {MAX_LOAD_NUMBER} között kell legyen.", extra={})

    now = datetime.datetime.now(datetime.timezone.utc)
    filters = TaskPanelAllFilters(
        user_id=user_id, scope=scope, include_archived=include_archived,
        exclude_done=exclude_done, overdue_only=overdue_only, now=now)
    overdue_first = case((_overdue_condition(now), 0), else_=1)
    try:
        with SessionLocal() as Session:
            total_tasks: int = Session.query(func.count(TaskRow.id)).filter(*filters).scalar() or 0
            rows = (
                Session.query(TaskRow.id, TaskRow.group_id)
                .filter(*filters)
                .order_by(
                    overdue_first.asc(), TaskRow.due_at.asc().nulls_last(),
                    TaskRow.created_at.desc(), TaskRow.id.asc())
                .offset((page_number - 1) * load_number)
                .limit(load_number)
                .all()
            )
            page_rows: list[tuple[UUID, UUID]] = [(row[0], row[1]) for row in rows]
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a csoportokon átívelő task panel lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})

    group_names = GroupNamesByID(ip=ip, group_ids=[group_id for _, group_id in page_rows])
    group_cover = GroupID()
    tasks: list[dict[str, Any]] = []
    for task_id, group_id in page_rows:
        payload: dict[str, Any] = dict(GetAllTaskParameter(ip=ip, task_id=task_id))
        payload["group_id"] = group_cover.encode(group_id)
        payload["group_name"] = group_names.get(group_id)
        tasks.append(payload)

    return {
        "tasks": tasks,
        "total_tasks": total_tasks,
        "total_pages": math.ceil(total_tasks / load_number) if total_tasks else 0,
        "current_page": page_number,
    }


def AssignedTaskCounts(ip: str, user_id: UUID) -> tuple[int, int]:
    """(nyitott, lejárt) a hozzám rendelt taskokból, egyetlen lekérdezéssel. A nyitott a
    `panel/all` (assigned_to_me, exclude_done) találatszáma, a lejárt az `overdue_only` találatszáma."""
    now = datetime.datetime.now(datetime.timezone.utc)
    filters = TaskPanelAllFilters(user_id=user_id, scope="assigned_to_me", exclude_done=True, now=now)
    try:
        with SessionLocal() as Session:
            row = Session.query(
                func.count(TaskRow.id),
                func.count(case((_overdue_condition(now), 1))),
            ).filter(*filters).one()
            return int(row[0] or 0), int(row[1] or 0)
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a task összesítők lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
