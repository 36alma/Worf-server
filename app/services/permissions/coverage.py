"""Ki mihez nyúlhat: a cselekvő jogosultságai fedjék le a célfiókét és az adott szerepkörét.

Szándékosan nincs benne szerepkörnév: minden döntés a jogosultságokból következik.
"""
from uuid import UUID

from core import PermissionDeniedError
from db.session import SessionLocal
from models import permission_model, role_permission_model, user_model

# Csak a legmagasabb szintű szerepkör kapja meg (lásd conf/default/link.py).
ROOT_PERMISSION = "system.root.access"
# Akinek ez megvan, az mások fiókját kezeli.
ACCOUNT_ADMIN_PERMISSION = "user.post.edit.admin.userprofil"


def role_permissions(role_id: UUID | None) -> set[str]:
    if role_id is None:
        return set()
    with SessionLocal() as Session:
        rows = (
            Session.query(permission_model.Permission.name)
            .join(role_permission_model.RolePermission,
                  role_permission_model.RolePermission.permission_id == permission_model.Permission.id)
            .filter(role_permission_model.RolePermission.role_id == role_id)
            .all()
        )
    return {row[0] for row in rows}


def user_permissions(user_id: UUID) -> set[str]:
    with SessionLocal() as Session:
        role_id = Session.query(user_model.User.role_id).filter(user_model.User.id == user_id).scalar()
    return role_permissions(role_id)


def require_coverage(ip: str, actor_id: UUID, user_id: UUID | None = None, role_id: UUID | None = None) -> None:
    """403, ha a célfióknak vagy a kiosztandó szerepkörnek van olyan joga, ami a cselekvőnek nincs."""
    needed = role_permissions(role_id)
    if user_id is not None:
        needed |= user_permissions(user_id)
    missing = needed - user_permissions(actor_id)
    if missing:
        message = "Nálad magasabb jogosultságú fiók vagy szerepkör nem módosítható."
        raise PermissionDeniedError(
            ip=ip, message=message, client_message=message,
            extra={"actor_id": str(actor_id), "user_id": str(user_id), "role_id": str(role_id),
                   "missing": sorted(missing)})
