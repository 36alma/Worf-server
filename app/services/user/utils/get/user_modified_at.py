import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserModifiedAt:
    """
    Felhasznalo modositasanak idopontjat adja vissza `user_id` alapjan.

    Returns:
        datetime.datetime: A `modified_at` mezo erteke.

    Raises:
        RecordNotFoundError: Ha a felhasznalohoz nincs modositasi ido rogzitve.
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
                        modified_at = db_user.modified_at
                        if isinstance(modified_at, datetime.datetime):
                            return modified_at
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A felhasznalo modositasanak "
                                "idopontja nem talalhato."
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
                        "modositasi idejenek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
