import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserEmailVerifiedAt:
    """
    Felhasznalo email hitelesitesenek idopontjat adja vissza `user_id` alapjan.

    Returns:
        datetime.datetime: Az `email_verified_at` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs rogzitett idopont.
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
                        email_verified_at = db_user.email_verified_at
                        if isinstance(email_verified_at, datetime.datetime):
                            return email_verified_at
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(USER_ID:{user_id}) A felhasznalo email "
                                f"hitelesitesenek idopontja nem talalhato."
                            ),
                        )
                    raise UserNotFoundError(
                        ip=ip,
                        message=f"(USER_ID:{user_id}) A megadott felhasznalo nem talalhato.",
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(USER_ID:{user_id}) Varatlan adatbazishiba a felhasznalo "
                        f"email hitelesitesi idejenek lekerdezese soran: {exc}"
                    ),
                )
