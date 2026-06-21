from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, UserNotFoundError
from db.session import SessionLocal
from models import user_model


class GetUserEmail:
    """
    Felhasznalo e-mail cimenek lekerdezese `user_id` alapjan.

    Az osztaly egy tranzakcios DB-lekerdezesben megkeresi a felhasznalot,
    majd visszaadja az `email` mezo tartalmat.

    Hasznalat:
        ```python
        from uuid import UUID
        from services.user.utils.get.user_email import GetUserEmail

        email = GetUserEmail(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
        )
        ```

    Returns:
        str: A felhasznalo e-mail cime.
        None: Akkor ha hibára futtunk

    Raises:
        UserNotFoundError: Ha a megadott felhasznalo nem letezik.
        DatabaseError: Barmilyen SQLAlchemy/adatbazis hiba eseten.
    """

    def __new__(cls, ip: str, user_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user:
                        return db_user.email
                    raise UserNotFoundError(
                        ip=ip,
                        message=f"(USER_ID:{user_id}) A megadott felhasznalo nem talalhato.",
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(USER_ID:{user_id}) Varatlan adatbazishiba a felhasznalo "
                        f"email cimenek lekerdezese soran: {exc}"
                    ),
                )
