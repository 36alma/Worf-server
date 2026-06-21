from typing import Literal
from uuid import UUID
from models import post_model
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError, logger


class DeletePost:
    """
        Bejegyzést töröl a `post_id` azonosító alapján.

        Args:
            ip (str): A kérés forrás IP-címe naplózáshoz és hibakontextushoz.
                Kötelező paraméter.
            post_id (UUID): A törlendő bejegyzés azonosítója.
                Kötelező paraméter.

        Returns:
            Literal[True] | None:
                - `True`, ha a bejegyzés törlése sikeresen megtörtént.
                - `None` csak akkor fordulhat elő, ha a vezérlés valamilyen okból
                  explicit visszatérés nélkül zárulna le (a jelenlegi logika szerint
                  ez normál esetben nem várható).

        Raises:
            RecordNotFoundError: Ha a `post_id`-hoz nem tartozik bejegyzés.
            DatabaseError: Ha SQLAlchemy adatbázishiba történik a törlés közben.

        Example:
            >>> from uuid import UUID
            >>> try:
            ...     deleted = DeletePost(
            ...         ip="192.168.1.20",
            ...         post_id=UUID("11111111-1111-1111-1111-111111111111"),
            ...     )
            ...     if deleted is True:
            ...         print("A bejegyzés sikeresen törölve.")
            ... except RecordNotFoundError as exc:
            ...     print(f"Nincs ilyen bejegyzés: {exc}")
            ... except DatabaseError as exc:
            ...     print(f"Adatbázis hiba történt: {exc}")
        """
    def __new__(cls, ip: str, user_id: UUID, post_id: UUID) -> None | Literal[True]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = Session.query(
                        post_model.Post).filter(
                        post_model.Post.id == post_id).first()
                    if db_post:
                        Session.delete(db_post)
                        logger.info(
                            ip=ip, e=f"(USER_ID:{user_id}) Bejegyzés törölve: {
                                db_post.title} (Post_id: {
                                db_post.id})")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message=f"(POST_ID:{post_id}) Bejegyzés nem található.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POST_ID:{post_id}) Váratlan adatbázishiba a bejegyzés törlésekor: {exc}")
