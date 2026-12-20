from models import user_model
from db.session import SessionLocal
from core import RecordNotFoundError, DatabaseError
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError


class GetUserRoleID():
    """
    A felhasználó azonosítójához tartozó szerepkör (role_id) kinyerése.

    Használat:
        >>> role_id = GetUserRoleID(ip="127.0.0.1", user_id=UUID("b7e1...))
        >>> print(role_id)  # UUID

    Visszatérési érték:
        - `UUID`: a felhasználóhoz tartozó `role_id`.

    Raises:
        RecordNotFoundError: ha a felhasználó nem létezik vagy inaktív.
        DatabaseError: ha váratlan adatbázishiba történik a felhasználó szerepkörének lekérdezésekor.
    """

    def __new__(cls, ip: str, user_id: UUID,) -> UUID:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user_role_id = Session.query(
                        user_model.User.role_id).filter(
                        user_model.User.id == user_id,
                        user_model.User.is_active == True).first()
                    if db_user_role_id:
                        return db_user_role_id[0]
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="A megadott felhasználó nem található vagy inaktív.", extra={"user_id": str(user_id)})
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a felhasználó szerepkörének lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
