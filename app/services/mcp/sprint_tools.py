from datetime import datetime
from typing import Any
from uuid import UUID

from core import ValidationError
from services.group.utils.get.group_id import GroupID
from services.mcp.access_control import ensure_group_read_access, ensure_scope
from services.mcp.auth import require_mcp_identity
from services.task.sprint import Sprint
from services.task.utils.get.cover import TaskIDCorver

_group_id_codec = GroupID()
_sprint_service = Sprint()
_task_id_codec = TaskIDCorver()


def _decode_group_id(group_id: str) -> UUID:
    try:
        return _group_id_codec.decode(group_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A group_id mező nem érvényes csoport azonosító.", extra={})


def _decode_sprint_id(sprint_id: str) -> UUID:
    try:
        return UUID(sprint_id)
    except (ValueError, TypeError):
        raise ValidationError(ip="Unknown", message="A sprint_id mező nem érvényes UUID.", extra={})


def create_sprint_impl(
    group_id: str,
    sprint_name: str,
    start_date: datetime,
    end_date: datetime,
    sprint_goal: str | None = None,
) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.create') on
    # api/v1/sprint_route.py::createsprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.create",
    )
    ensure_scope(identity, "group.sprint.create")
    sprint_id = _sprint_service.CreateSprint(
        ip=identity.ip, group_id=gid, sprint_name=sprint_name,
        start_date=start_date, end_date=end_date, sprint_goal=sprint_goal,
    )
    return {"sprint_id": str(sprint_id)}


def modify_sprint_impl(
    group_id: str,
    sprint_id: str,
    sprint_name: str | None = None,
    sprint_goal: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.modify') on
    # api/v1/sprint_route.py::modifysprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.modify",
    )
    ensure_scope(identity, "group.sprint.modify")
    changes = _sprint_service.ModifySprint(
        ip=identity.ip, sprint_id=_decode_sprint_id(sprint_id), group_id=gid,
        sprint_name=sprint_name, sprint_goal=sprint_goal,
        start_date=start_date, end_date=end_date,
    )
    return {"sprint_id": sprint_id, "changes": changes}


def delete_sprint_impl(group_id: str, sprint_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.delete') on
    # api/v1/sprint_route.py::deletesprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.delete",
    )
    ensure_scope(identity, "group.sprint.delete")
    deleted = _sprint_service.DeleteSprint(ip=identity.ip, sprint_id=_decode_sprint_id(sprint_id), group_id=gid)
    return {"sprint_id": sprint_id, "deleted": deleted}


def start_sprint_impl(group_id: str, sprint_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.start') on
    # api/v1/sprint_route.py::startsprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.start",
    )
    ensure_scope(identity, "group.sprint.start")
    sprint = _sprint_service.StartSprint(
        ip=identity.ip, sprint_id=_decode_sprint_id(sprint_id), group_id=gid)
    return {"sprint_id": sprint_id, "status": sprint.status}


def close_sprint_impl(group_id: str, sprint_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.close') on
    # api/v1/sprint_route.py::closesprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.close",
    )
    ensure_scope(identity, "group.sprint.close")
    result = _sprint_service.CloseSprint(
        ip=identity.ip, sprint_id=_decode_sprint_id(sprint_id), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {
        "sprint_id": sprint_id,
        "status": result["sprint"].status,
        "unassigned_task_ids": [
            _task_id_codec.encode(task_id) for task_id in result["unassigned_task_ids"]
        ],
        "archived_task_ids": [
            _task_id_codec.encode(task_id) for task_id in result["archived_task_ids"]
        ],
    }


def get_sprint_impl(group_id: str, sprint_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.read') on
    # api/v1/sprint_route.py::getsprint.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.read",
    )
    ensure_scope(identity, "group.sprint.read")
    sprint = _sprint_service.GetSprint(ip=identity.ip, sprint_id=_decode_sprint_id(sprint_id), group_id=gid)
    return sprint.model_dump(mode="json")


def list_sprints_impl(group_id: str, limit: int = 50) -> list[dict[str, Any]]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.sprint.read') on
    # api/v1/sprint_route.py::listsprints.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.sprint.read",
    )
    ensure_scope(identity, "group.sprint.read")
    sprints = _sprint_service.ListSprints(ip=identity.ip, group_id=gid, limit=limit)
    return [sprint.model_dump(mode="json") for sprint in sprints]
