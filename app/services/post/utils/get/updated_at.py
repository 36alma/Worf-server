import datetime
from uuid import UUID

from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError


class GetPostUpdatedAt:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `updated_at` ertekehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Hibakontextushoz hasznalt
                kotelezo parameter.
            post_id (UUID): A lekerdezett bejegyzes egyedi azonositoja.
                Kotelezo parameter.

        Returns:
            datetime.datetime: A bejegyzes utolso modositasi idopontja.

        Raises:
            RecordNotFoundError: Ha a megadott `post_id` nem letezik.
            DatabaseError: Ha SQLAlchemy hiba lep fel a lekerdezes kozben.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.updated_at import GetPostUpdatedAt

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            updated_at = GetPostUpdatedAt(ip="203.0.113.10", post_id=post_id)
            print(updated_at.isoformat())

            # 2) Hibakezeles
            try:
                GetPostUpdatedAt(ip="203.0.113.10", post_id=post_id)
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
                        return db_post.updated_at
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes modositasi ideje nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "modositasi idejenek lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
