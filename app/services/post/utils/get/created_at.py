import datetime
from uuid import UUID

from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError


class GetPostCreatedAt:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `created_at` mezojehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Kotelezo parameter.
            post_id (UUID): A bejegyzes egyedi azonositoja. Kotelezo parameter.

        Returns:
            datetime.datetime: A bejegyzes letrehozasi idopontja.

        Raises:
            RecordNotFoundError: Ha a `post_id` alapjan nincs rekord.
            DatabaseError: Ha SQLAlchemy hiba lep fel a tranzakcio soran.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.created_at import GetPostCreatedAt

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            created_at = GetPostCreatedAt(ip="203.0.113.10", post_id=post_id)
            print(created_at.isoformat())

            # 2) Hibakezeles
            try:
                GetPostCreatedAt(ip="203.0.113.10", post_id=post_id)
            except RecordNotFoundError as exc:
                print(f"Nincs ilyen bejegyzes: {exc}")
            except DatabaseError as exc:
                print(f"Adatbazis hiba: {exc}")
            ```
    """

    def __new__(cls, ip: str, post_id: UUID) -> datetime.datetime:  # type: ignore[misc]

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id == post_id)
                        .first()
                    )
                    if db_post:
                        return db_post.created_at
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes letrehozasi ideje nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "letrehozasi idejenek lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
