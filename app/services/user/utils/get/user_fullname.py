from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserFullName:
    """
    Felhasznalo teljes nevenek lekerdezese `user_id` alapjan.

    Ez az osztaly egyetlen DB-lekerdezest futtat tranzakcioban, majd
    visszaadja a felhasznalo teljes nevet.

    Hasznalat:
        ```python
        from uuid import UUID
        from services.user.utils.get.user_fullname import GetUserFullName

        full_name = GetUserFullName(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
        )
        ```

    Returns:
        str: A felhasznalo teljes neve.

    Raises:
        RecordNotFoundError: Ha a nincs ervenyesteljes neve.
        UserNotFoundError: Ha a nincs ilyen user.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> str:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        fullname = db_user.full_name
                        if isinstance(fullname, str):
                            return fullname
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A felhasznalo teljes neve nem talalhato.",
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
                        "teljes nevenek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
