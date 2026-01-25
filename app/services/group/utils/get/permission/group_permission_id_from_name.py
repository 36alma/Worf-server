from uuid import UUID
from models import group_permissions_model
from db.session import SessionLocal
from core import RecordNotFoundError, DatabaseError
from sqlalchemy.exc import SQLAlchemyError


class GetGroupPermissionIDFromName():
    """
    Csoporthoz tartozó jogosultság azonosítóját adja vissza a jogosultság neve alapján.

    Használat:
        >>> permission_id = GetGroupPermissionIDFromName(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("123e4567-e89b-12d3-a456-426614174000"),
        ...     group_permission_name="edit",
        ... )

    Visszatérés:
        - `uuid.UUID`: a megtalált jogosultság elsődleges kulcsa.

    Hibák:
        - `RecordNotFoundError`: ha a megadott névvel nem található jogosultság a csoportban.
        - `DatabaseError`: váratlan adatbázishiba a lekérdezés közben.
    """
    def __new__(cls,ip:str,group_id:UUID,group_permission_name:str)-> UUID|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = Session.query(group_permissions_model.GroupRolePermissions).filter(group_permissions_model.GroupRolePermissions.name == group_permission_name, group_permissions_model.GroupRolePermissions.group_id == group_id).first()
                    if db_group_permission:
                        return db_group_permission.id
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id}, PERMISSION_NAME:{group_permission_name}) "
                                "Csoport jogosultság nem található a megadott név alapján."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}, PERMISSION_NAME:{group_permission_name}) "
                        f"Váratlan adatbázishiba a jogosultság lekérdezésekor: {exc}"
                    ),
                )
