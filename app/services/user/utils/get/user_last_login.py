import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserLastLogin:
    """
    Felhasznalo utolso bejelentkezesi idejenek lekerdezese `user_id` alapjan.

    Returns:
        datetime.datetime: A `last_login` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalonak nincs utolso login ideje.
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> datetime.datetime:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        last_login = db_user.last_login
                        if isinstance(last_login, datetime.datetime):
                            return last_login
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A felhasznalo utolso "
                                "bejelentkezesi ideje nem talalhato."
                            ),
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
                        "utolso bejelentkezesi idejenek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
