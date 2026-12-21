from uuid import UUID
from db.session import SessionLocal
from models import role_permission_model, role_model, permission_model
from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, MissingPrerequisites


class CheckRolePermissionExits():
    """
    Szerepkör és jogosultság kapcsolat létezésének ellenőrzése ID vagy név alapján.

    Meghívás:
    - közvetlenül a class név hívásával (a logika a `__new__`-ben van)

    Példa:
    ```python
    exists = CheckRolePermissionExits(ip="127.0.0.1", role_id=role_uuid, permission_id=perm_uuid)
    exists_by_name = CheckRolePermissionExits(ip="127.0.0.1", role_name="admin", permission_name="group.create")
    ```

    Visszatérési érték:
    - `True`: a kapcsolat létezik
    - `False`: a kapcsolat nem létezik

    Raise:
    - `MissingPrerequisites`: ha nincs megadva megfelelő szerepkör és jogosultság azonosítás
    - `DatabaseError`: adatbázis hiba esetén
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str | bool = False,
        role_id: UUID | None = None,
        role_name: str | None = None,
        permission_id: UUID | None = None,
        permission_name: str | None = None,
    ) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if role_id is not None and permission_id is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.id == role_id).first()
                        if not db_role:
                            return False
                        db_permission = Session.query(
                            permission_model.Permission).filter(
                            permission_model.Permission.id == permission_id).first()
                        if not db_permission:
                            return False
                        db_role_permission = (
                            Session.query(role_permission_model.RolePermission)
                            .filter(
                                and_(
                                    role_permission_model.RolePermission.role_id == db_role.id,
                                    role_permission_model.RolePermission.permission_id == db_permission.id,
                                )
                            )
                            .first()
                        )
                        return bool(db_role_permission)
                    elif role_name is not None and permission_name is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.name == role_name).first()
                        if not db_role:
                            return False
                        db_permission = Session.query(permission_model.Permission).filter(
                            permission_model.Permission.name == permission_name).first()
                        if not db_permission:
                            return False
                        db_role_permission = (
                            Session.query(role_permission_model.RolePermission)
                            .filter(
                                and_(
                                    role_permission_model.RolePermission.role_id == db_role.id,
                                    role_permission_model.RolePermission.permission_id == db_permission.id,
                                )
                            )
                            .first()
                        )
                        return bool(db_role_permission)
                    else:
                        raise MissingPrerequisites(
                            ip=ip,
                            extra={},
                            message=(
                                "Kapcsolat ellenőrzéshez `role_id` és `permission_id` "
                                "vagy `role_name` és `permission_name` megadása kötelező."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    extra={"error_type": type(exc).__name__, "role_id": str(role_id), "role_name": str(role_name), "permission_id": str(permission_id), "permission_name": str(permission_name), "error_message": str(exc)},
                    message="Váratlan adatbázishiba a szerepkör és jogosultság kapcsolat ellenőrzésekor.",
                )
