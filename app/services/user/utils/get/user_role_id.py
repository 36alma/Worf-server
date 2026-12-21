from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from models import user_model
from db.session import SessionLocal


class GetUserRoleID:
    """
    Felhasznalo szerepkor-azonositojanak lekerdezese `user_id` alapjan.

    Az osztaly tranzakcioban keresi meg a felhasznalot, majd visszaadja
    a hozzarendelt `role_id` erteket.

    Hasznalat:
        ```python
        from uuid import UUID
        from services.user.utils.get.user_role_id import GetUserRoleID

        role_id = GetUserRoleID(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
        )
        ```

    Returns:
        UUID: A felhasznalo szerepkorenek azonositoja.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs ervenyes szerepkor rendelve.
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> UUID:  # type: ignore[misc]
        """
        Visszaadja a felhasznalo `role_id` erteket.

        Args:
            ip (str): A hivo IP cime hibalogokhoz.
            user_id (UUID): A cel felhasznalo azonositoja.

        Returns:
            UUID: A felhasznalo szerepkor-azonositoja.

        Raises:
            RecordNotFoundError: Ha a `role_id` mezoben nincs UUID.
            UserNotFoundError: Ha a felhasznalo nem talalhato.
            DatabaseError: Vartalan SQLAlchemy hiba eseten.
        """
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        role_id = db_user.role_id
                        if isinstance(role_id, UUID):
                            return role_id
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A felhasznalo szerepkore nem talalhato.",
                            extra={"user_id": str(user_id)},
                        )
                    raise UserNotFoundError(
                        ip=ip,
                        message="A megadott felhasznalo nem talalhato.",
                        extra={"user_id": str(user_id)},
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Varatlan adatbazishiba a felhasznalo "
                        "szerepkorenek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
