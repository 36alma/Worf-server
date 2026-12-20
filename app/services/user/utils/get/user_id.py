from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserID:
    """
    Felhasznalo azonositojanak lekerdezese `user_id` alapjan.

    Az osztaly tranzakcioban keresi meg a felhasznalot, majd visszaadja
    az `id` mezot.

    Returns:
        UUID: A felhasznalo azonositoja.

    Raises:
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> UUID:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        return db_user.id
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
                        "azonositojanak lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
