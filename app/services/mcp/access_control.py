from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, InsufficientScopeError, PermissionDeniedError
from db.session import SessionLocal
from models import group_members_models, permission_model, role_permission_model
from services.group.utils.get.roleandpermissionislinked import RoleAndPermissionIsLinked
from services.mcp.auth import MCPIdentity
from services.permissions.utils.getuserroleid import GetUserRoleID


def ensure_scope(identity: MCPIdentity, permission: str) -> None:
    """OAuth 2.1 scope-enforcement MCP tool hívásokhoz.

    Mirrors RequiredPermissions.__check_scope (services/permissions/permissions.py):
    a natív (nem-OAuth) tokennél nincs hatása; OAuth-kliens tokennél a token `scope`
    claimjének tartalmaznia kell a kért permission-t, különben a hívás — jóllehet a
    felhasználó szerepköre egyébként jogosult lenne rá — elutasításra kerül
    (403 insufficient_scope, least-privilege: a token csak a ténylegesen engedélyezett
    scope-okra jogosít, nem a user teljes szerepkörére).
    """
    if not identity.enforce_scope:
        return
    if permission not in identity.scopes:
        raise InsufficientScopeError(
            ip=identity.ip, permission=permission,
            message=f"MCP tool call missing scope '{permission}'.",
            extra={"user_id": str(identity.user_id)},
        )


def _membership_role_id(ip: str, group_id: UUID, user_id: UUID) -> tuple[bool, UUID | None]:
    """Return (is_member, group_role_id).

    group_role_id may be None even when is_member is True (a member with no
    role assigned yet). The value is pulled out of the ORM row while the
    session is still open — SessionLocal has the SQLAlchemy default
    expire_on_commit=True, so returning the row itself and reading an
    attribute off it after the session closes would raise
    DetachedInstanceError.
    """
    with SessionLocal() as db:
        try:
            with db.begin():
                row = (
                    db.query(group_members_models.GroupMembers)
                    .filter(
                        group_members_models.GroupMembers.group_id == group_id,
                        group_members_models.GroupMembers.user_id == user_id,
                    )
                    .first()
                )
                if row is None:
                    return False, None
                return True, row.group_role_id
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Unexpected database error while checking group membership.",
                extra={"error_type": type(exc).__name__, "group_id": str(group_id), "user_id": str(user_id), "error_message": str(exc)},
            )


def ensure_group_member(ip: str, group_id: UUID, user_id: UUID) -> None:
    """Raise PermissionDeniedError unless user_id is a member of group_id.

    No group-role-permission-string check here — used only where no
    relevant permission string exists in the catalog (get_group in
    read_tools.py: the REST equivalent, `group.get.group`, is an unrelated
    admin-only permission for reading *any* group, not a per-member "read
    your own group" permission).
    """
    is_member, _ = _membership_role_id(ip, group_id, user_id)
    if not is_member:
        raise PermissionDeniedError(
            ip=ip,
            message="User is not a member of this group.",
            extra={"group_id": str(group_id), "user_id": str(user_id)},
        )


def ensure_group_read_access(ip: str, group_id: UUID, user_id: UUID, permission: str) -> None:
    """Raise PermissionDeniedError unless user_id is a member of group_id AND
    their group role carries `permission`. Mirrors
    @RequiredGroupPermissions(permission) from services.permissions.group_permissions.
    """
    is_member, group_role_id = _membership_role_id(ip, group_id, user_id)
    if not is_member:
        raise PermissionDeniedError(
            ip=ip,
            message="User is not a member of this group.",
            extra={"group_id": str(group_id), "user_id": str(user_id)},
        )
    linked = RoleAndPermissionIsLinked(
        ip=ip, group_id=group_id, group_role_name=None,
        group_role_id=group_role_id, group_permission_name=permission,
    )
    if linked is not True:
        raise PermissionDeniedError(
            ip=ip,
            message=f"Group role is missing permission '{permission}'.",
            extra={"group_id": str(group_id), "user_id": str(user_id)},
        )


def ensure_global_permission(ip: str, user_id: UUID, permission: str) -> None:
    """Raise PermissionDeniedError unless user_id's global role carries
    `permission`. Mirrors @RequiredPermissions(permission) from
    services.permissions.permissions.

    Duplicates the RolePermission<->Permission join from
    RequiredPermissions' internals because no standalone equivalent of
    RoleAndPermissionIsLinked exists yet for the global permission domain.
    Only a None-check is done on the query result, so no detached-instance
    risk here.
    """
    role_id = GetUserRoleID(ip=ip, user_id=user_id)
    with SessionLocal() as db:
        try:
            with db.begin():
                linked = (
                    db.query(role_permission_model.RolePermission)
                    .join(
                        permission_model.Permission,
                        permission_model.Permission.id
                        == role_permission_model.RolePermission.permission_id,
                    )
                    .filter(
                        role_permission_model.RolePermission.role_id == role_id,
                        permission_model.Permission.name == permission,
                    )
                    .first()
                )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Unexpected database error while checking role permission.",
                extra={"error_type": type(exc).__name__, "user_id": str(user_id), "permission": str(permission), "error_message": str(exc)},
            )
    if linked is None:
        raise PermissionDeniedError(
            ip=ip, message=f"Role is missing permission '{permission}'.", extra={"user_id": str(user_id)},
        )
