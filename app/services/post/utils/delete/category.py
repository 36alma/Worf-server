from typing import Literal
from uuid import UUID
from models import post_category
from db.session import SessionLocal
from core import logger, RecordNotFoundError, DatabaseError, DatabaseRecordError
from sqlalchemy.exc import SQLAlchemyError, IntegrityError


class DeletePostCategory:
    """
        Kategória törlése `post_category_id` alapján.

        Args:
            ip (str): A kérés forrás IP-címe naplózáshoz és hibakontextushoz.
                Kötelező paraméter.
            post_category_id (UUID): A törlendő bejegyzéskategória egyedi azonosítója.
                Kötelező paraméter.

        Returns:
            Literal[True] | None:
                - `True`, ha a törlés sikeres volt.
                - `None` normál működésben nem várt ág; csak akkor fordulhat elő,
                  ha a vezérlés explicit visszatérés nélkül zárulna.

        Raises:
            RecordNotFoundError: Ha a megadott `post_category_id` nem található.
            DatabaseRecordError: Ha integritási hiba miatt a törlés nem hajtható végre.
            DatabaseError: Egyéb SQLAlchemy adatbázis-hibák esetén.

        Example:
            >>> from uuid import UUID
            >>> try:
            ...     deleted = DeletePostCategory(
            ...         ip="203.0.113.10",
            ...         post_category_id=UUID("11111111-1111-1111-1111-111111111111"),
            ...     )
            ...     if deleted is True:
            ...         print("Kategória sikeresen törölve.")
            ... except RecordNotFoundError as exc:
            ...     print(f"Nem található kategória: {exc}")
            ... except DatabaseRecordError as exc:
            ...     print(f"Integritási hiba: {exc}")
            ... except DatabaseError as exc:
            ...     print(f"Adatbázis hiba: {exc}")
    """
    def __new__(cls, ip: str, post_category_id: UUID) -> None | Literal[True]:  # type: ignore[misc]
        """
        Args:
            ip (str): A kérés forrás IP-címe naplózáshoz és hibakontextushoz.
                Kötelező paraméter.
            post_category_id (UUID): A törlendő bejegyzéskategória egyedi azonosítója.
                Kötelező paraméter.
        """
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_post_category = Session.query(
                        post_category.PostCategory).filter(
                        post_category.PostCategory.id == post_category_id).first()
                    if db_post_category:
                        Session.delete(db_post_category)
                        logger.info(ip, {"post_category_name": str(db_post_category.name), "post_category_id": str(db_post_category.id)}, "Bejegyzés kategória törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="Bejegyzés kategória nem található.", extra={"post_category_id": str(post_category_id)})
                except IntegrityError as exc:
                    raise DatabaseRecordError(
                        ip=ip,
                        message="Sikertelen kategória törlés: integritási szabály sérül.",
                        extra={"error_type": type(exc).__name__, "post_category_id": str(post_category_id), "error_message": str(exc)})
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message="Váratlan adatbázishiba a kategória törlésekor.",
                        extra={"error_type": type(exc).__name__, "post_category_id": str(post_category_id), "error_message": str(exc)})
