from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from uuid import UUID


class GetPostIsGlobal:
    """
        Konstruktor-szeru lekerdezes a bejegyzes `is_global` mezojehez.

        Args:
            ip (str): A hivas forrasanak IP-cime. Kotelezo parameter.
            post_id (UUID): A lekerdezett bejegyzes egyedi azonositoja.
                Kotelezo parameter.

        Returns:
            bool: `True`, ha a bejegyzes globalis; egyebkent `False`.

        Raises:
            RecordNotFoundError: Ha nincs rekord a megadott `post_id`-hoz.
            DatabaseError: Ha SQLAlchemy hiba lep fel a lekerdezes soran.

        Example:
            ```python
            from uuid import UUID
            from core import DatabaseError, RecordNotFoundError
            from app.services.post.utils.get.is_global import GetPostIsGlobal

            post_id = UUID("11111111-1111-1111-1111-111111111111")

            # 1) Alap hasznalat
            is_global = GetPostIsGlobal(ip="203.0.113.10", post_id=post_id)
            print(is_global)

            # 2) Hibakezeles
            try:
                GetPostIsGlobal(ip="203.0.113.10", post_id=post_id)
            except RecordNotFoundError as exc:
                print(f"Nincs ilyen bejegyzes: {exc}")
            except DatabaseError as exc:
                print(f"Adatbazis hiba: {exc}")
            ```
    """
    def __new__(cls, ip: str, post_id: UUID) -> bool:  # type: ignore[misc]

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id == post_id)
                        .first()
                    )
                    if db_post:
                        return db_post.is_global
                    raise RecordNotFoundError(
                        ip=ip,
                        message="Bejegyzes globalis allapota nem talalhato.",
                        extra={"post_id": str(post_id)},
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    "Varatlan adatbazishiba a bejegyzes "
                    "globalis allapotanak lekeresekor."
                ),
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)},
            )
