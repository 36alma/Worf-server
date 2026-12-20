from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import (
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
)


def GetMemberGroupPermissionNames(ip: str, group_id: UUID, user_id: UUID) -> frozenset[str] | None:
    """A felhasználó csoportszerepkörének összes jogosultság-neve az adott csoportban.

    `None`, ha a felhasználó nem tagja a csoportnak; üres halmaz, ha tag, de nincs
    szerepköre (vagy a szerepkör nem ehhez a csoporthoz tartozik). A szerepkör
    feloldása ugyanaz, mint `RequiredGroupPermissions`-ben (a tagság-rekord
    `group_role_id`-ja), így a menü sosem mutat többet, mint amit a végpont enged.
    """
    try:
        with SessionLocal() as db:
            member = (
                db.query(group_members_models.GroupMembers.group_role_id)
                .filter(
                    group_members_models.GroupMembers.group_id == group_id,
                    group_members_models.GroupMembers.user_id == user_id,
                )
                .first()
            )
            if member is None:
                return None
            if member.group_role_id is None:
                return frozenset()
            rows = (
                db.query(group_permissions_model.GroupPermissions.name)
                .join(
                    group_role_permission_model.GroupRolePermission,
                    group_role_permission_model.GroupRolePermission.group_permission_id
                    == group_permissions_model.GroupPermissions.id,
                )
                .join(
                    group_roles_model.GroupRoles,
                    group_roles_model.GroupRoles.id
                    == group_role_permission_model.GroupRolePermission.group_role_id,
                )
                .filter(
                    group_role_permission_model.GroupRolePermission.group_role_id == member.group_role_id,
                    group_roles_model.GroupRoles.group_id == group_id,
                )
                .all()
            )
            return frozenset(row.name for row in rows)
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip,
            message="Váratlan adatbázishiba a csoportjogosultságok lekérdezése közben.",
            extra={"error_type": type(exc).__name__, "group_id": str(group_id), "user_id": str(user_id), "error_message": str(exc)},
        )
