import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserTotpEnableAt:
    """
    Felhasznalo 2FA bekapcsolasanak idopontjat adja vissza `user_id` alapjan.

    Returns:
        datetime.datetime: A `totp_enable_at` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs 2FA bekapcsolasi ido.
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
                        totp_enable_at = db_user.totp_enable_at
                        if isinstance(totp_enable_at, datetime.datetime):
                            return totp_enable_at
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A felhasznalo 2FA "
                                "bekapcsolasanak idopontja nem talalhato."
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
                        "2FA bekapcsolasi idejenek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
