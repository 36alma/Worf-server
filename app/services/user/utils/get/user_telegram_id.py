from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserTelegramID:
    """
    Felhasznalo Telegram azonositojanak lekerdezese `user_id` alapjan.

    Returns:
        int: A `telegram_id` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs Telegram azonosito rogzitve.
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> int:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        telegram_id = db_user.telegram_id
                        if isinstance(telegram_id, int):
                            return telegram_id
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A felhasznalo Telegram "
                                "azonositoja nem talalhato."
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
                        "Telegram azonositojanak lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
