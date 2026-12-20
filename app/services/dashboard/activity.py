"""Csoportokon átívelő "Legutóbbi tevékenységek" folyam (task- és jegyzőkönyv-események).

Két forrás van, mindkettőnek `group_id`/`user_id`/`action_type`/`created_at` oszlopa van, ezért a forrásonként
külön (limit+1) sort kérünk le, és Pythonban fésüljük össze - így nincs PG enum-típusütközés egy UNION-ben.
A jogosultság a lekérdezésben van: csak azokból a csoportokból jön elem, ahol a hívó aktív tag, és megvan a
forrás olvasási joga (`group.task.read`, illetve `group.minutes.read`); a többi csendben kimarad."""
import base64
import binascii
import datetime
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, ValidationError, logger
from db.session import SessionLocal
from models import (
    MeetingMinutesStatus,
    meeting_minutes_history_model,
    meeting_minutes_model,
    task_history_model,
    task_model,
    user_model,
)
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.permissions.group_scope import GroupIdsWithPermissions, GroupNamesByID
from services.task.utils.get.cover import TaskIDCorver
from services.user.utils.get.user_id_corver import UserID
from utils.isoutc import IsoUtc

TASK_ENTITY = "task"
MINUTES_ENTITY = "minutes"
TASK_PERMISSIONS: tuple[str, ...] = ("group.task.read",)
MINUTES_PERMISSIONS: tuple[str, ...] = ("group.minutes.read",)
MAX_LOAD_NUMBER = 50
MAX_VALUE_LENGTH = 200

TaskHistory = task_history_model.TaskHistory
TaskAction = task_history_model.TaskHistoryActionType
MinutesHistory = meeting_minutes_history_model.MeetingMinutesHistory
MinutesAction = meeting_minutes_history_model.MeetingMinutesHistoryActionType

# Jegyzőkönyvből csak a mérföldkő-események kerülnek a folyamba: a mezőszintű szerkesztések zajosak, a vázlat
# (DRAFT) állapotú jegyzőkönyv tárgya pedig nem szivároghat ki (ezért a DRAFT-ok le is vannak szűrve).
MINUTES_MILESTONES: tuple[MinutesAction, ...] = (
    MinutesAction.FINALIZED, MinutesAction.WITNESS_APPROVED,
    MinutesAction.WITNESS_REJECTED, MinutesAction.APPROVED,
)
# Ezeknél az old/new érték nyers belső azonosító (user/sprint/task UUID) vagy hosszú szöveg: nem adjuk ki.
TASK_HIDDEN_VALUE_ACTIONS: frozenset[TaskAction] = frozenset({
    TaskAction.ASSIGNEE_CHANGED, TaskAction.REPORTER_CHANGED,
    TaskAction.SPRINT_CHANGED, TaskAction.DESCRIPTION_CHANGED,
    TaskAction.PARENT_CHANGED,
})


@dataclass(frozen=True)
class Entry:
    created_at: datetime.datetime
    id: UUID
    entity: str
    entity_id: UUID
    group_id: UUID
    actor_id: UUID | None
    action: str
    title: str
    key: str | None
    old_value: str | None
    new_value: str | None


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)


def _encode_cursor(entry: Entry) -> str:
    raw = f"{IsoUtc(entry.created_at)}|{entry.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(ip: str, value: str) -> tuple[datetime.datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        timestamp, raw_id = raw.split("|", 1)
        return _as_utc(datetime.datetime.fromisoformat(timestamp)), UUID(raw_id)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise ValidationError(ip=ip, message="A `before` érték nem érvényes kurzor.", extra={})


def _before(
    created_at_column: Any, id_column: Any, cursor: tuple[datetime.datetime, UUID] | None,
) -> ColumnElement[bool] | None:
    """Kurzor-feltétel a (created_at, id) szerinti csökkenő rendezéshez; azonos időbélyegnél az id dönt."""
    if cursor is None:
        return None
    created_at, row_id = cursor
    return or_(created_at_column < created_at, and_(created_at_column == created_at, id_column < row_id))


def _to_group_uuid(ip: str, raw_value: str) -> UUID:
    cleaned = raw_value.strip()
    try:
        return GroupID().decode(cleaned)
    except Exception:
        try:
            return UUID(cleaned)
        except ValueError as e:
            logger.debug(ip, {"error_type": type(e).__name__}, "A group_id nem érvényes UUID.")
            raise ValidationError(ip=ip, message="A group_id mező nem érvényes csoport azonosító.", extra={})


def ParseActivityTypes(ip: str, types: list[str] | None) -> dict[str, set[str] | None]:
    """`types` -> {entitás: None (minden esemény) | {művelet-nevek}}. Egy token vagy csak entitás ("task"),
    vagy entitás.művelet ("task.status_changed"). Hiányzó/üres lista: minden entitás, minden művelet."""
    if not types:
        return {TASK_ENTITY: None, MINUTES_ENTITY: None}
    parsed: dict[str, set[str] | None] = {}
    for token in types:
        entity, _, action = token.strip().lower().partition(".")
        if entity not in (TASK_ENTITY, MINUTES_ENTITY):
            raise ValidationError(ip=ip, message="Ismeretlen tevékenység típus.", extra={})
        if not action:
            parsed[entity] = None
            continue
        current = parsed.get(entity, set())
        if current is not None:  # None = az egész entitás már kérve van
            current.add(action.upper())
            parsed[entity] = current
    return parsed


def _action_members(ip: str, enum_cls: Any, names: set[str] | None, allowed: tuple[Any, ...] | None) -> list[Any]:
    members = list(allowed) if allowed is not None else list(enum_cls)
    if names is None:
        return members
    unknown = names - {member.name for member in enum_cls}
    if unknown:
        raise ValidationError(ip=ip, message="Ismeretlen tevékenység művelet.", extra={"unknown_field": str(sorted(unknown)[0].lower())})
    return [member for member in members if member.name in names]


def _truncate(value: str | None) -> str | None:
    if value is None or len(value) <= MAX_VALUE_LENGTH:
        return value
    return value[:MAX_VALUE_LENGTH] + "…"


def _task_entries(
    Session: OrmSession, ip: str, user_id: UUID, group_id: UUID | None, actions: set[str] | None,
    cursor: tuple[datetime.datetime, UUID] | None, limit: int,
) -> list[Entry]:
    members = _action_members(ip, TaskAction, actions, None)
    if not members:
        return []
    query = (
        Session.query(TaskHistory, task_model.Task.summary, task_model.Task.issue_key)
        .join(task_model.Task, task_model.Task.id == TaskHistory.task_id)
        .filter(
            TaskHistory.group_id.in_(GroupIdsWithPermissions(user_id, TASK_PERMISSIONS)),
            TaskHistory.action_type.in_(members))
    )
    if group_id is not None:
        query = query.filter(TaskHistory.group_id == group_id)
    condition = _before(TaskHistory.created_at, TaskHistory.id, cursor)
    if condition is not None:
        query = query.filter(condition)
    rows = query.order_by(TaskHistory.created_at.desc(), TaskHistory.id.desc()).limit(limit).all()
    return [
        Entry(
            created_at=_as_utc(history.created_at), id=history.id, entity=TASK_ENTITY,
            entity_id=history.task_id, group_id=history.group_id, actor_id=history.user_id,
            action=history.action_type.name, title=summary, key=issue_key,
            old_value=None if history.action_type in TASK_HIDDEN_VALUE_ACTIONS else _truncate(history.old_value),
            new_value=None if history.action_type in TASK_HIDDEN_VALUE_ACTIONS else _truncate(history.new_value),
        )
        for history, summary, issue_key in rows
    ]


def _minutes_entries(
    Session: OrmSession, ip: str, user_id: UUID, group_id: UUID | None, actions: set[str] | None,
    cursor: tuple[datetime.datetime, UUID] | None, limit: int,
) -> list[Entry]:
    members = _action_members(ip, MinutesAction, actions, MINUTES_MILESTONES)
    if not members:
        return []
    minutes = meeting_minutes_model.MeetingMinutes
    query = (
        Session.query(MinutesHistory, minutes.subject)
        .join(minutes, minutes.id == MinutesHistory.minutes_id)
        .filter(
            MinutesHistory.group_id.in_(GroupIdsWithPermissions(user_id, MINUTES_PERMISSIONS)),
            MinutesHistory.action_type.in_(members),
            minutes.status != MeetingMinutesStatus.DRAFT,
            minutes.deleted_at.is_(None))
    )
    if group_id is not None:
        query = query.filter(MinutesHistory.group_id == group_id)
    condition = _before(MinutesHistory.created_at, MinutesHistory.id, cursor)
    if condition is not None:
        query = query.filter(condition)
    rows = query.order_by(MinutesHistory.created_at.desc(), MinutesHistory.id.desc()).limit(limit).all()
    return [
        Entry(
            created_at=_as_utc(history.created_at), id=history.id, entity=MINUTES_ENTITY,
            entity_id=history.minutes_id, group_id=history.group_id, actor_id=history.user_id,
            action=history.action_type.name, title=subject, key=None, old_value=None, new_value=None,
        )
        for history, subject in rows
        if history.minutes_id is not None
    ]


def _actor_names(Session: OrmSession, actor_ids: set[UUID]) -> dict[UUID, str | None]:
    if not actor_ids:
        return {}
    rows = Session.query(user_model.User.id, user_model.User.full_name).filter(
        user_model.User.id.in_(actor_ids)).all()
    return {row[0]: row[1] for row in rows}


def _render(ip: str, entries: list[Entry], actor_names: dict[UUID, str | None]) -> list[dict[str, Any]]:
    group_names = GroupNamesByID(ip=ip, group_ids=[entry.group_id for entry in entries])
    group_cover, user_cover = GroupID(), UserID()
    task_cover, minutes_cover = TaskIDCorver(), MeetingMinutesIDCorver()
    items: list[dict[str, Any]] = []
    for entry in entries:
        entity_cover = task_cover if entry.entity == TASK_ENTITY else minutes_cover
        items.append({
            "type": f"{entry.entity}.{entry.action.lower()}",
            "actor": (
                {"user_id": user_cover.encode(entry.actor_id), "fullname": actor_names.get(entry.actor_id)}
                if entry.actor_id is not None else None
            ),
            "occurred_at": IsoUtc(entry.created_at),
            "entity": {
                "type": entry.entity,
                "id": entity_cover.encode(entry.entity_id),
                "title": entry.title,
                "key": entry.key,
            },
            "group_id": group_cover.encode(entry.group_id),
            "group_name": group_names.get(entry.group_id),
            "old_value": entry.old_value,
            "new_value": entry.new_value,
        })
    return items


def ListDashboardActivity(
    ip: str, user_id: UUID, before: str | None = None, load_number: int = 20,
    group_id: str | None = None, types: list[str] | None = None,
) -> dict[str, Any]:
    """Legújabb elöl; kurzor-lapozás: a `next_before` értéket kell `before`-ként visszaküldeni
    (a folyam végén `null`). Nem elérhető csoportra szűrve üres eredmény jön, nem 403."""
    if not 1 <= load_number <= MAX_LOAD_NUMBER:
        raise ValidationError(ip=ip, message=f"A betöltési méret 1 és {MAX_LOAD_NUMBER} között kell legyen.", extra={})
    cursor = _decode_cursor(ip, before) if before else None
    group_uuid = _to_group_uuid(ip, group_id) if group_id else None
    wanted = ParseActivityTypes(ip, types)
    fetch = load_number + 1
    try:
        with SessionLocal() as Session:
            entries: list[Entry] = []
            if TASK_ENTITY in wanted:
                entries += _task_entries(Session, ip, user_id, group_uuid, wanted[TASK_ENTITY], cursor, fetch)
            if MINUTES_ENTITY in wanted:
                entries += _minutes_entries(Session, ip, user_id, group_uuid, wanted[MINUTES_ENTITY], cursor, fetch)
            entries.sort(key=lambda entry: (entry.created_at, entry.id.int), reverse=True)
            page = entries[:load_number]
            actor_names = _actor_names(Session, {entry.actor_id for entry in page if entry.actor_id is not None})
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message="Hiba a tevékenységfolyam lekérdezésekor.", extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
    return {
        "items": _render(ip, page, actor_names),
        "next_before": _encode_cursor(page[-1]) if len(entries) > load_number else None,
    }
