from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from uuid import UUID


class GetPostContent:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `content` mezojehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Kotelezo parameter, amely
                a hibalogban is felhasznalhato.
            post_id (UUID): A bejegyzes egyedi azonositoja. Kotelezo.

        Returns:
            str | None: A bejegyzes tartalma. `None` lehet, ha a rekord letezik,
            de a `content` oszlop erteke `NULL`.

        Raises:
            RecordNotFoundError: Ha a megadott `post_id`-val nincs rekord.
            DatabaseError: Ha SQLAlchemy hiba lep fel a lekerdezes soran.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.content import GetPostContent

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            content = GetPostContent(ip="203.0.113.10", post_id=post_id)
            print(content)

            # 2) Hibakezeles
            try:
                GetPostContent(ip="203.0.113.10", post_id=post_id)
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
                        return db_post.content
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes tartalma nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "tartalmanak lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
