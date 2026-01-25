from uuid import UUID
from db.session import SessionLocal
from models import group_permissions_model
from core import RecordNotFoundError,logger,DatabaseRecordError,DatabaseError
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
class DeleteGroupPermission():
    """
    Egy csoportjogosultság törlését végzi el az `id` alapján.

    Használat
    ----------
    >>> from uuid import UUID
    >>> DeleteGroupPermission(
    ...     ip="127.0.0.1",
    ...     group_permission_id=UUID("12345678-1234-1234-1234-123456789abc"),
    ... )

    Visszatérési érték
    ------------------
    `True` - ha a törlés sikeres volt és a rekord eltávolításra került.

    Kivétel
    -------
    - `RecordNotFoundError`: ha a megadott azonosítóval nem létezik rekord.
    - `DatabaseRecordError`: ha integritási szabály sérül a törléskor.
    - `DatabaseError`: egyéb, váratlan adatbázishiba vagy SQLAlchemy kivétel.
    """
    def __new__(cls,ip:str,group_permission_id:UUID):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = Session.query(group_permissions_model.GroupRolePermissions).filter(group_permissions_model.GroupRolePermissions.id == group_permission_id).first()
                    if db_group_permission:
                        Session.delete(db_group_permission)
                        logger.info(ip=ip,e=f"Csoport jogosultság törölve: {db_group_permission.name} (id: {db_group_permission.id})")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_PERMISSION_ID:{group_permission_id}) Csoport jogosultság nem található.",
                        )
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_PERMISSION_ID:{group_permission_id}) A csoport jogosultság törlése sikertelen: "
                        f"integritási szabály sérült. Részletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_PERMISSION_ID:{group_permission_id}) Váratlan adatbázishiba a csoport jogosultság törlésekor: {exc}"
                    ),
                )
