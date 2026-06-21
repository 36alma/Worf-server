from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserEmailVerified:
    """
    Felhasznalo email hitelesitesi allapotanak lekerdezese `user_id` alapjan.

    Returns:
        bool: Az `email_verified` mezo erteke.

    Raises:
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> bool:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        return db_user.email_verified
                    raise UserNotFoundError(
                        ip=ip,
                        message=f"(USER_ID:{user_id}) A megadott felhasznalo nem talalhato.",
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(USER_ID:{user_id}) Varatlan adatbazishiba a felhasznalo "
                        f"email hitelesitesi allapotanak lekerdezese soran: {exc}"
                    ),
                )
