from core import DatabaseError, logger
from db.session import SessionLocal
from models import user_model
from sqlalchemy.exc import SQLAlchemyError
from uuid import UUID


class CheckUserIdExists:
    """
    Felhasználó azonosító létezésének ellenőrzése.

    Az osztály példányosítás nélkül hívható, mert az ellenőrzés a `__new__` metódusban történik.

    Example:
        >>> from uuid import UUID
        >>> exists = CheckUserIdExists(user_id=UUID("00000000-0000-0000-0000-000000000001"))

    Args:
        user_id (UUID): Az ellenőrizni kívánt felhasználó azonosítója.

    Returns:
        bool: `True`, ha a felhasználó létezik, különben `False`.

    Raises:
        SQLAlchemyError: A lekérdezés során felmerülő adatbázis kivétel változtatás nélkül továbbdobódhat.
    """

    def __new__(cls, user_id: UUID, ip: str | bool = False) -> bool:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                db_user = (
                    Session.query(user_model.User)
                    .filter(user_model.User.id == user_id)
                    .first()
                )
                if db_user is not None:
                    logger.access(ip, {"user_id": str(user_id)}, "Felhasználó létezik.")
                    return True
                logger.access(ip, {"user_id": str(user_id)}, "Felhasználó nem található.")
                return False
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a felhasználó ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
