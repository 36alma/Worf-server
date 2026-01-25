from uuid import UUID
from models import group_permissions_model
from db.session import SessionLocal
from core import RecordNotFoundError, DatabaseError
from sqlalchemy.exc import SQLAlchemyError


class GetGroupPermissionNameFromID():
    """Csoport-jogosultság név lekérdezése azonosító alapján.

    A híváskor a példányosítás azonnal végrehajtja a lekérdezést és visszaadja
    a jogosultság nevét, vagy kivételt dob hiba esetén.

    Példa::

        name = GetGroupPermissionNameFromID(
            ip="203.0.113.10",
            group_id=UUID("01234567-89ab-cdef-0123-456789abcdef"),
            group_permission_id=UUID("fedcba98-7654-3210-fedc-ba9876543210"),
        )

    Visszatérés: `str` - a keresett jogosultság neve.

    Raise: `RecordNotFoundError` ha az azonosító nem található;
           `DatabaseError` váratlan adatbázishiba esetén.
    """
    def __new__(cls,ip:str,group_id:UUID,group_permission_id:UUID)-> str|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = Session.query(group_permissions_model.GroupRolePermissions).filter(group_permissions_model.GroupRolePermissions.id == group_permission_id, group_permissions_model.GroupRolePermissions.group_id == group_id).first()
                    if db_group_permission:
                        return db_group_permission.name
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
