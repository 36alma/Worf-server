from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from uuid import UUID


class GetPostAuthorID:
    """
        Konstruktor-szeru lekerdezes a bejegyzes szerzoazonositojahoz.

        Args:
            ip (str): A hivas forrasanak IP-cime. Hibak es audit logok
                kontextusakent kerul felhasznalasra. Kotelezo.
            post_id (UUID): A bejegyzes egyedi azonositoja. Kotelezo.

        Returns:
            UUID | None: A `author_id` mező erteke. Akkor lehet `None`, ha a
            rekord letezik, de az adatbazisban az oszlop erteke `NULL`.

        Raises:
            RecordNotFoundError: Ha a `post_id`-hoz nem tartozik bejegyzes.
            DatabaseError: Ha SQLAlchemy alapu adatbazishiba tortenik.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.author_id import GetPostAuthorID

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Leggyakoribb hasznalat
            author_id = GetPostAuthorID(ip="203.0.113.10", post_id=post_id)
            print(author_id)

            # 2) Hibakezeles
            try:
                GetPostAuthorID(ip="203.0.113.10", post_id=post_id)
            except RecordNotFoundError as exc:
                print(f"Nincs ilyen bejegyzes: {exc}")
            except DatabaseError as exc:
                print(f"Adatbazis hiba: {exc}")
            ```
        """
    def __new__(cls, ip: str, post_id: UUID) -> UUID | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id == post_id)
                        .first()
                    )
                    if db_post:
                        return db_post.author_id
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes szerzoazonositoja nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "szerzoazonositojanak lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
