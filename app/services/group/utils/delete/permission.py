from uuid import UUID
from db.session import SessionLocal
from models import group_permissions_model
from core import RecordNotFoundError, logger, DatabaseRecordError, DatabaseError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class DeleteGroupPermission():
    """
    Globális csoport-jogosultság törlése azonosító alapján.

    A művelet a `group_permissions` táblából törli a kiválasztott rekordot.
    A kapcsolódó role-linkek (`group_role_permission`) adatbázis oldali
    kaszkád szabályok szerint eltávolításra kerülnek.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_id`: törlendő globális jogosultság azonosító.

    Visszatérés:
    - `True`: ha a rekord sikeresen törlődött.

    Kivétel:
    - `RecordNotFoundError`: ha a megadott jogosultság nem létezik.
    - `DatabaseRecordError`: integritási hiba esetén.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """
    def __new__(cls, ip: str, group_permission_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = Session.query(group_permissions_model.GroupPermissions).filter(
                        group_permissions_model.GroupPermissions.id == group_permission_id).first()
                    if db_group_permission:
                        Session.delete(db_group_permission)
                        logger.info(ip, {"group_permission_name": str(db_group_permission.name), "group_permission_id": str(db_group_permission.id)}, "Csoport jogosultság törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoport jogosultság nem található.",
                            extra={"group_permission_id": str(group_permission_id)},
                        )
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A csoport jogosultság törlése sikertelen: integritási szabály sérült.",
                    extra={"error_type": type(exc).__name__, "group_permission_id": str(group_permission_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoport jogosultság törlésekor.",
                    extra={"error_type": type(exc).__name__, "group_permission_id": str(group_permission_id), "error_message": str(exc)},
                )
