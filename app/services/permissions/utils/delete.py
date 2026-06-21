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
                            ip=ip,
                            e=f"Jogosultság törölve: {db_permission.name} (ID:{db_permission.id})",
                        )
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(PERMISSION_ID:{permission_id}) Jogosultság nem található.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(PERMISSION_ID:{permission_id}) Váratlan adatbázishiba a jogosultság törlésekor: {exc}"
                    ),
                )
