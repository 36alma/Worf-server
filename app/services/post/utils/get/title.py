from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from uuid import UUID


class GetPostTitle:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `title` mezojehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Kotelezo parameter.
                Hibalogokban es audit kontextusban szerepel.
            post_id (UUID): A bejegyzes egyedi azonositoja. Kotelezo parameter.

        Returns:
            str | None: A bejegyzes cime. `None` lehet, ha a rekord letezik,
            de a `title` mezo adatbazisban `NULL`.

        Raises:
            RecordNotFoundError: Ha a megadott `post_id` nem letezik.
            DatabaseError: Ha adatbazis oldali (SQLAlchemy) hiba tortenik.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.title import GetPostTitle

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            title = GetPostTitle(ip="203.0.113.10", post_id=post_id)
            print(title)

            # 2) Hibakezeles
            try:
                GetPostTitle(ip="203.0.113.10", post_id=post_id)
            except RecordNotFoundError as exc:
                print(f"Nincs ilyen bejegyzes: {exc}")
            except DatabaseError as exc:
                print(f"Adatbazis hiba: {exc}")
            ```
    """
    def __new__(cls, ip: str, post_id: UUID) -> str | None:  # type: ignore[misc]

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id == post_id)
                        .first()
                    )
                    if db_post:
                        return db_post.title
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzés címe nem található.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Váratlan adatbázishiba a bejegyzés "
                    "címének lekérésekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
