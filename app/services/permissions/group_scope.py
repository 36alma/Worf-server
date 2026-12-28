"""Csoportokon átívelő (user-scope-os) lekérdezések közös jogosultsági alapja.

A `RequiredGroupPermissions` dekorátor egyetlen `group_id`-ra ellenőriz, ezért a "minden csoportomban"
jellegű végpontok (witness/pending/all, task/panel/all, naptár és dashboard összesítők) a jogosultságot
a LEKÉRDEZÉSBEN érvényesítik: csak azokból a csoportokból jön adat, ahol a hívó jelenleg is aktív tag, és a
csoportszerepköre a kért jogok MINDEGYIKÉVEL rendelkezik. A jogosulatlan csoportok csendben kimaradnak
(nincs 403), és nem is szivárognak ki."""
from collections.abc import Iterable, Sequence
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, PermissionDeniedError
from db.session import SessionLocal
from models import (
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    groups_model,
    permission_model,
    role_permission_model,
    user_model,
)

# Ez a globális jog jelenti azt, hogy a felhasználó bármely csoportot adminisztrálhat (alapból: root, admin).
GROUP_ADMIN_PERMISSION = "group.admin.role.management"


def IsGroupAdmin(user_id: UUID) -> bool:
    Permission, RolePermission, User = permission_model.Permission, role_permission_model.RolePermission, user_model.User
    statement = (
        select(RolePermission.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .join(User, User.role_id == RolePermission.role_id)
        .where(User.id == user_id, User.is_active.is_(True), Permission.name == GROUP_ADMIN_PERMISSION)
    )
    with SessionLocal() as Session:
        return Session.execute(statement).first() is not None


def EnsureCanAdministerGroup(ip: str, user_id: UUID, group_id: UUID) -> None:
    """A globális jog (pl. `group.modify.base`) önmagában nem ad hozzáférést idegen csoporthoz: a hívónak a csoport
    tagjának vagy csoport-adminnak kell lennie."""
    Members = group_members_models.GroupMembers
    statement = select(Members.id).where(Members.group_id == group_id, Members.user_id == user_id)
    with SessionLocal() as Session:
        member = Session.execute(statement).first() is not None
    if not member and not IsGroupAdmin(user_id):
        raise PermissionDeniedError(
            ip=ip, message="Permission denied.", extra={"group_id": str(group_id), "user_id": str(user_id)})


def GroupIdsWithPermissions(user_id: UUID, permissions: Sequence[str]) -> Select[tuple[UUID]]:
    """Azon csoportok azonosítói (subquery), ahol a felhasználó aktív tag, és a csoportszerepköre
    az összes megadott csoportjoggal rendelkezik. Üres `permissions` esetén hibát dob, mert az
    "összes jog" üres halmaza minden tagságot átengedne."""
    if not permissions:
        raise ValueError("A permissions lista nem lehet üres.")
    unique_permissions = tuple(dict.fromkeys(permissions))
    return (
        select(group_members_models.GroupMembers.group_id)
        .join(user_model.User, user_model.User.id == group_members_models.GroupMembers.user_id)
        .join(
            group_role_permission_model.GroupRolePermission,
            group_role_permission_model.GroupRolePermission.group_role_id
            == group_members_models.GroupMembers.group_role_id,
        )
        .join(
            group_permissions_model.GroupPermissions,
            group_permissions_model.GroupPermissions.id
            == group_role_permission_model.GroupRolePermission.group_permission_id,
        )
        .where(
            group_members_models.GroupMembers.user_id == user_id,
            user_model.User.is_active.is_(True),
            group_permissions_model.GroupPermissions.name.in_(unique_permissions),
        )
        .group_by(group_members_models.GroupMembers.group_id)
        .having(func.count(func.distinct(group_permissions_model.GroupPermissions.name)) == len(unique_permissions))
    )


def GroupNamesByID(ip: str, group_ids: Iterable[UUID]) -> dict[UUID, str]:
    """A megadott csoportok neve egyetlen lekérdezéssel (N+1 helyett)."""
    wanted = set(group_ids)
    if not wanted:
        return {}
    try:
        with SessionLocal() as Session:
            rows = Session.query(groups_model.Groups.id, groups_model.Groups.name).filter(
                groups_model.Groups.id.in_(wanted)).all()
            return {row[0]: row[1] for row in rows}
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message="Hiba a csoportnevek lekérdezésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


def UserIdsWithGroupPermissions(
        ip: str | bool, group_id: UUID, user_ids: Iterable[UUID], permissions: Sequence[str]) -> set[UUID]:
    """A megadott felhasználók közül azok, akik a csoport aktív tagjai, és a csoportszerepkörük a kért jogok
    MINDEGYIKÉVEL rendelkezik (egyetlen lekérdezés). Az értesítések címzettjeinek jogosultsági szűrője: aki nem
    láthatja a tartalmat, értesítést sem kaphat róla. Üres `permissions` esetén hibát dob (ld. fent)."""
    if not permissions:
        raise ValueError("A permissions lista nem lehet üres.")
    wanted = set(user_ids)
    if not wanted:
        return set()
    unique_permissions = tuple(dict.fromkeys(permissions))
    statement = (
        select(group_members_models.GroupMembers.user_id)
        .join(user_model.User, user_model.User.id == group_members_models.GroupMembers.user_id)
        .join(
            group_role_permission_model.GroupRolePermission,
            group_role_permission_model.GroupRolePermission.group_role_id
            == group_members_models.GroupMembers.group_role_id,
        )
        .join(
            group_permissions_model.GroupPermissions,
            group_permissions_model.GroupPermissions.id
            == group_role_permission_model.GroupRolePermission.group_permission_id,
        )
        .where(
            group_members_models.GroupMembers.group_id == group_id,
            group_members_models.GroupMembers.user_id.in_(wanted),
            user_model.User.is_active.is_(True),
            group_permissions_model.GroupPermissions.name.in_(unique_permissions),
        )
        .group_by(group_members_models.GroupMembers.user_id)
        .having(func.count(func.distinct(group_permissions_model.GroupPermissions.name)) == len(unique_permissions))
    )
    try:
        with SessionLocal() as Session:
            return set(Session.execute(statement).scalars().all())
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message="Hiba a címzettek jogosultságának ellenőrzésekor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
