from uuid import UUID
from db.session import SessionLocal
from models import permission_model
from core import RecordNotFoundError, DatabaseError, logger
from sqlalchemy.exc import SQLAlchemyError


class DeletePermission():
    """
    Jogosultság törlésére szolgáló segédosztály.

    Használat:
        ```python
        from services.permissions.utils.delete import DeletePermission
        from uuid import UUID

        siker = DeletePermission(ip="192.0.2.10", permission_id=UUID("12345678-1234-1234-1234-1234567890ab"))
        ```

    Visszatérési érték:
        - `True`, ha a megadott jogosultságot sikeresen törölte.

    Kivétel:
        - `RecordNotFoundError`, ha a `permission_id` nem található az adatbázisban.
        - `DatabaseError`, ha váratlan SQLAlchemy/DB hiba lép fel törlés közben.
    """
    def __new__(cls, ip: str | bool, permission_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_permission = Session.query(
                        permission_model.Permission).filter(
                        permission_model.Permission.id == permission_id).first()
                    if db_permission:
                        Session.delete(db_permission)
                        logger.info(
                            ip,
                            {"permission_name": db_permission.name, "permission_id": str(db_permission.id)},
                            "Jogosultság törölve.",
                        )
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Jogosultság nem található.",
                            extra={"permission_id": str(permission_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a jogosultság törlésekor.",
                    extra={"error_type": type(exc).__name__, "permission_id": str(permission_id), "error_message": str(exc)},
                )
