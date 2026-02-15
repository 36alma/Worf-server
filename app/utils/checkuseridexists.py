from db.session import SessionLocal
from models import user_model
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

    def __new__(cls, user_id: UUID) -> bool:
        with SessionLocal() as Session:
            db_user = (
                Session.query(user_model.User)
                .filter(user_model.User.id == user_id)
                .first()
            )
            return db_user is not None
