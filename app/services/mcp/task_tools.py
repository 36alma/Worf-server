from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from core import ValidationError
from services.group.utils.get.group_id import GroupID
from services.mcp.access_control import ensure_group_read_access, ensure_scope
from services.mcp.auth import require_mcp_identity
from services.task.task import TaskServices
from services.task.utils.get.cover import TaskIDCorver
from services.user.utils.get.user_id_corver import UserID

_group_id_codec = GroupID()
_task_id_codec = TaskIDCorver()
_user_id_codec = UserID()


def _decode_group_id(group_id: str) -> UUID:
    try:
        return _group_id_codec.decode(group_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A group_id mező nem érvényes csoport azonosító.", extra={})


def _decode_task_id(task_id: str) -> UUID:
    try:
        return _task_id_codec.decode(task_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A task_id mező nem érvényes task azonosító.", extra={})


def _decode_optional_user_id(user_id: str | None) -> UUID | None:
    if not user_id:
        return None
    try:
        return _user_id_codec.decode(user_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A user_id mező nem érvényes felhasználó azonosító.", extra={})


def _encode_task_payload(payload: dict[str, Any]) -> dict[str, Any]:
    encoded = dict(payload)
    for key in ("id", "task_id", "parent_task_id"):
        if isinstance(encoded.get(key), UUID):
            encoded[key] = _task_id_codec.encode(encoded[key])
    return encoded


def create_task_impl(
    group_id: str,
    issue_key: str,
    summary: str,
    description: str | None = None,
    task_type: str = "TASK",
    status: str = "TODO",
    priority: str = "MEDIUM",
    reporter_id: str | None = None,
    assignee_id: str | None = None,
    parent_task_id: str | None = None,
    story_points: int | None = None,
    sprint_id: str | None = None,
) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.task.create') on
    # api/v1/task_route.py::createtask.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.task.create",
    )
    ensure_scope(identity, "group.task.create")
    task_id = TaskServices.create_task(
        ip=identity.ip,
        issue_key=issue_key,
        summary=summary,
        description=description,
        task_type=task_type,
        status=status,
        priority=priority,
        reporter_id=_decode_optional_user_id(reporter_id),
        assignee_id=_decode_optional_user_id(assignee_id),
        group_id=gid,
        parent_task_id=_decode_task_id(parent_task_id) if parent_task_id else None,
        story_points=story_points,
        sprint_id=UUID(sprint_id) if sprint_id else None,
        actor_user_id=identity.user_id,
    )
    return {"task_id": _task_id_codec.encode(task_id)}


def modify_task_impl(
    group_id: str,
    task_id: str,
    summary: str | None = None,
    description: str | None = None,
    task_type: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    assignee_id: str | None = None,
    reporter_id: str | None = None,
    story_points: int | None = None,
    due_at: datetime | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    is_archived: bool | None = None,
    sprint_id: str | None = None,
    unassign_sprint: bool = False,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.task.modify') on
    # api/v1/task_route.py::modifytask.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.task.modify",
    )
    ensure_scope(identity, "group.task.modify")
    tid = _decode_task_id(task_id)
    changes = TaskServices.modify_task(
        ip=identity.ip,
        task_id=tid,
        group_id=gid,
        summary=summary,
        description=description,
        task_type=task_type,
        status=status,
        priority=priority,
        assignee_id=_decode_optional_user_id(assignee_id),
        reporter_id=_decode_optional_user_id(reporter_id),
        story_points=story_points,
        due_at=due_at,
        started_at=started_at,
        completed_at=completed_at,
        is_archived=is_archived,
        sprint_id=UUID(sprint_id) if sprint_id else None,
        unassign_sprint=unassign_sprint,
        actor_user_id=identity.user_id,
    )
    return {"task_id": task_id, "changes": changes}


def delete_task_impl(group_id: str, task_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.task.delete') on
    # api/v1/task_route.py::deletetask.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.task.delete",
    )
    ensure_scope(identity, "group.task.delete")
    tid = _decode_task_id(task_id)
    deleted = TaskServices.delete_task(ip=identity.ip, task_id=tid, group_id=gid)
    return {"task_id": task_id, "deleted": deleted}


def get_task_impl(group_id: str, task_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.task.read') on
    # api/v1/task_route.py::gettask.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.task.read",
    )
    ensure_scope(identity, "group.task.read")
    tid = _decode_task_id(task_id)
    task = TaskServices.get_task(ip=identity.ip, task_id=tid, group_id=gid)
    return _encode_task_payload(task)


def list_tasks_impl(
    group_id: str,
    page_number: int = 1,
    load_task_number: int = 20,
    scope: Literal["all", "assigned_to_me", "reported_by_me"] = "all",
    sprint_id: str | None = None,
    backlog_only: bool = False,
    include_archived: bool = False,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.task.read') on
    # api/v1/task_route.py::gettaskpanel.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.task.read",
    )
    ensure_scope(identity, "group.task.read")
    panel = TaskServices.get_task_panel(
        ip=identity.ip,
        user_id=identity.user_id,
        group_id=gid,
        page_number=page_number,
        load_task_number=load_task_number,
        scope=scope,
        sprint_id=UUID(sprint_id) if sprint_id else None,
        backlog_only=backlog_only,
        include_archived=include_archived,
    )
    panel["tasks"] = [_encode_task_payload(task) for task in panel["tasks"]]
    return panel
