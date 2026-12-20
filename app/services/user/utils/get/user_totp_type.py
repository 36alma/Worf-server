from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserTotpType:
    """
    Felhasznalo TOTP tipusanak lekerdezese `user_id` alapjan.

    Returns:
        user_model.Totp_Type: Az `totp_type` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs TOTP tipus beallitva.
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> user_model.Totp_Type:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        totp_type = db_user.totp_type
                        if isinstance(totp_type, user_model.Totp_Type):
                            return totp_type
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A felhasznalo TOTP tipusa nem talalhato.",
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
                        "TOTP tipusanak lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
