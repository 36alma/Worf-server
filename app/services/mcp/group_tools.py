from typing import Any
from uuid import UUID

from core import ValidationError
from schemas.IN import (
    AddGroupMemberRole,
    CreateAddUserToGroup,
    CreateGroup,
    DeleteRemoveUserFromGroup,
    ModifyGroupMemberRole,
    RemoveGroupMemberRole,
)
from services.group.group import Group
from services.group.utils.get.group_id import GroupID
from services.mcp.access_control import ensure_global_permission, ensure_group_read_access, ensure_scope
from services.mcp.auth import require_mcp_identity

_group_service = Group()

# A Group() metódusai `Bearer`-t öröklő Input sémákat várnak, de a `Bearer` mezőt
# maguk sosem olvassák (a group_id/user_id már dekódolva van a hívás előtt) - MCP
# hívásnál nincs nyers JWT, ezért egy placeholder értéket adunk át.
_MCP_PLACEHOLDER_BEARER = "mcp-internal"


def create_group_impl(name: str, description: str | None = None) -> dict[str, Any] | None:
    identity = require_mcp_identity()
    # Mirrors @RequiredPermissions('group.create') on api/v1/group_route.py::creategroup.
    ensure_global_permission(ip=identity.ip, user_id=identity.user_id, permission="group.create")
    ensure_scope(identity, "group.create")
    return _group_service.creategroup(
        ip=identity.ip,
        group=CreateGroup(Bearer=_MCP_PLACEHOLDER_BEARER, name=name, description=description),
        actor_id=identity.user_id,
    )


def add_group_member_impl(group_id: str, user_id: str) -> dict[str, Any] | None:
    identity = require_mcp_identity()
    # Mirrors @RequiredPermissions('group.create.add.usertogroup') on
    # api/v1/group_route.py::createaddusertogroup.
    ensure_global_permission(
        ip=identity.ip, user_id=identity.user_id, permission="group.create.add.usertogroup")
    ensure_scope(identity, "group.create.add.usertogroup")
    return _group_service.createaddusertogroup(
        ip=identity.ip,
        group=CreateAddUserToGroup(Bearer=_MCP_PLACEHOLDER_BEARER, group_id=group_id, user_id=user_id),
        actor_id=identity.user_id,
    )


def remove_group_member_impl(group_id: str, user_id: str) -> dict[str, Any] | None:
    identity = require_mcp_identity()
    # Mirrors @RequiredPermissions('group.delete.remove.userfromgroup') on
    # api/v1/group_route.py::deleteremoveuserfromgroup.
    ensure_global_permission(
        ip=identity.ip, user_id=identity.user_id, permission="group.delete.remove.userfromgroup")
    ensure_scope(identity, "group.delete.remove.userfromgroup")
    return _group_service.deleteremoveuserfromgroup(
        ip=identity.ip,
        group=DeleteRemoveUserFromGroup(Bearer=_MCP_PLACEHOLDER_BEARER, group_id=group_id, user_id=user_id),
        actor_id=identity.user_id,
    )


def _decode_group_id_for_scope_check(group_id: str) -> UUID:
    try:
        return GroupID().decode(group_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A group_id mező nem érvényes csoport azonosító.", extra={})


def assign_group_member_role_impl(group_id: str, user_id: str, group_role_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id_for_scope_check(group_id)
    # Mirrors @RequiredGroupPermissions('group.role.modify') on
    # api/v1/group_route.py's member-role-modify route.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.role.modify",
    )
    ensure_scope(identity, "group.role.modify")
    return _group_service.addgroupmemberrole(
        ip=identity.ip,
        group=AddGroupMemberRole(
            Bearer=_MCP_PLACEHOLDER_BEARER, group_id=group_id, user_id=user_id,
            group_role_id=group_role_id,
        ),
    )


def modify_group_member_role_impl(group_id: str, user_id: str, group_role_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id_for_scope_check(group_id)
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.role.modify",
    )
    ensure_scope(identity, "group.role.modify")
    return _group_service.modifygroupmemberrole(
        ip=identity.ip,
        group=ModifyGroupMemberRole(
            Bearer=_MCP_PLACEHOLDER_BEARER, group_id=group_id, user_id=user_id,
            group_role_id=group_role_id,
        ),
    )


def remove_group_member_role_impl(group_id: str, user_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id_for_scope_check(group_id)
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.role.modify",
    )
    ensure_scope(identity, "group.role.modify")
    return _group_service.removegroupmemberrole(
        ip=identity.ip,
        group=RemoveGroupMemberRole(Bearer=_MCP_PLACEHOLDER_BEARER, group_id=group_id, user_id=user_id),
    )
