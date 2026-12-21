from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from uuid import UUID


class GetPostGroupID:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `group_id` mezojehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Kotelezo parameter.
            post_id (UUID): A lekerdezett bejegyzes egyedi azonositoja.
                Kotelezo parameter.

        Returns:
            UUID | None: A bejegyzes csoportazonositoja. `None` lehet, ha a
            rekord letezik, de a `group_id` oszlop `NULL`.

        Raises:
            RecordNotFoundError: Ha nem talalhato rekord a `post_id` alapjan.
            DatabaseError: Ha SQLAlchemy hiba tortenik a lekerdezes kozben.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.group_id import GetPostGroupID

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            group_id = GetPostGroupID(ip="203.0.113.10", post_id=post_id)
            print(group_id)

            # 2) Hibakezeles
            try:
                GetPostGroupID(ip="203.0.113.10", post_id=post_id)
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
                        return db_post.group_id
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes csoportazonositoja nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "csoportazonositojanak lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
