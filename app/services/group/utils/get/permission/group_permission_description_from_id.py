from uuid import UUID
from models import group_permissions_model
from db.session import SessionLocal
from core import RecordNotFoundError, DatabaseError
from sqlalchemy.exc import SQLAlchemyError


class GetGroupPermissionDescriptionFromID():
    """
    Csoport‑jogosultság leírását adja vissza azonosító alapján.

    Használat:
        ```python
        description = GetGroupPermissionDescriptionFromID(
            ip="203.0.113.1",
            group_id=UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
            group_permission_id=UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
        )
        ```

    Visszatérés:
        - `str`: a jogosultság leírása sikeres lekérdezéskor.

    Kivétel:
        - `RecordNotFoundError`: ha a megadott csoporthoz nem tartozik ilyen jogosultság.
        - `DatabaseError`: váratlan adatbázishiba esetén.
    """
    def __new__(cls,ip:str,group_id:UUID,group_permission_id:UUID)-> str|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = Session.query(group_permissions_model.GroupRolePermissions).filter(group_permissions_model.GroupRolePermissions.id == group_permission_id, group_permissions_model.GroupRolePermissions.group_id == group_id).first()
                    if db_group_permission:
                        return db_group_permission.description
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id}, PERMISSION_ID:{group_permission_id}) "
                                "Csoport jogosultság nem található a megadott azonosító alapján."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}, PERMISSION_ID:{group_permission_id}) "
                        f"Váratlan adatbázishiba a jogosultság lekérdezésekor: {exc}"
                    ),
                )
