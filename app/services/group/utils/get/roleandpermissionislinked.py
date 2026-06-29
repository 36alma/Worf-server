from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import group_role_permission_model
from services.group.utils.get.permission.group_permission_id_from_name import (
    GetGroupPermissionIDFromName,
)
from services.group.utils.get.roles.group_role_id_from_name import GetGroupRoleIDFromName


class RoleAndPermissionIsLinked:
    """
    Szerepkör és jogosultság kapcsolatának ellenőrzése a `group_role_permission` táblában.

    Az osztály azt dönti el, hogy egy adott csoport szerepköréhez hozzá van-e
    rendelve egy megadott jogosultság. A hívás működhet közvetlen ID-kkel,
    vagy név alapján történő feloldással is.

    Működés röviden:
    - Ha `group_role_id` nincs megadva, akkor a `group_role_name` + `group_id`
      alapján feloldja a szerepkör azonosítóját.
    - Ha `group_permission_id` nincs megadva, akkor a
      `group_permission_name` alapján feloldja a jogosultság azonosítóját.
    - Ezután ellenőrzi, hogy létezik-e a role-permission kapcsolat.

    Meghívás példa:
    ``` python
    >>> is_linked = RoleAndPermissionIsLinked(
    ...     ip="203.0.113.10",
    ...     group_id=UUID("12345678-1234-1234-1234-123456789abc"),
    ...     group_role_name="admin",
    ...     group_permission_name="group:member:read",
    ... )
    >>> is_linked
    True
    ```
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_id: UUID,
        group_role_name: str | None,
        group_role_id: UUID | None = None,
        group_permission_name: str | None = None,
        group_permission_id: UUID | None = None,
    ) -> bool | None:
        """
        Visszaadja, hogy a megadott szerepkör és jogosultság össze van-e linkelve.

        Paraméterek:
        - `ip`: kliens IP naplózáshoz és hibakezeléshez.
        - `group_id`: a csoport azonosítója (név alapú role feloldásnál kötelező).
        - `group_role_name`: szerepkör neve (ha `group_role_id` nincs megadva).
        - `group_role_id`: szerepkör azonosítója (opcionális, elsődleges).
        - `group_permission_name`: jogosultság neve
          (ha `group_permission_id` nincs megadva).
        - `group_permission_id`: jogosultság azonosítója (opcionális, elsődleges).

        Visszatérés:
        - `True`: ha a kapcsolat létezik.
        - `False`: ha a kapcsolat nem létezik.
        - `None`: ha role vagy permission sem azonosítható
          (nincs elegendő bemenet a feloldáshoz).

        Kivétel:
        - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
        """

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if group_role_id is None:
                        if group_role_name is None:
                            return None
                        group_role_id = GetGroupRoleIDFromName(
                            ip=ip, group_id=group_id, group_role_name=group_role_name)
                    if group_permission_id is None:
                        if group_permission_name is None:
                            return None
                        group_permission_id = GetGroupPermissionIDFromName(
                            ip=ip, group_permission_name=group_permission_name,)
                    db_link = Session.query(group_role_permission_model.GroupRolePermission).filter(
                        group_role_permission_model.GroupRolePermission.group_role_id == group_role_id,
                        group_role_permission_model.GroupRolePermission.group_permission_id == group_permission_id,
                    ).first()
                    return db_link is not None
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    message=(
                        f"(GROUP_ID:{group_id}, GROUP_ROLE_ID:{group_role_id}, "
                        f"GROUP_PERMISSION_ID:{group_permission_id}) "
                        "Varatlan adatbazishiba a role-permission kapcsolat "
                        f"ellenorzese soran: {exc}"
                    ),
                    ip=ip,
                )
