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
                        logger.info(
                            ip=ip, e=f"Csoport jogosultság törölve: {
                                db_group_permission.name} (id: {
                                db_group_permission.id})")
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
