from uuid import UUID
from models.post.post_category import PostCategory
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError, logger


class CreatePostCategory():
    """
        Új bejegyzéskategóriát hoz létre, majd visszaadja annak azonosítóját.

        Args:
            cls (type): Az osztály referencia. Kötelező technikai paraméter
                `__new__` metódus esetén.
            ip (str): A kérés forrás IP-címe. Kötelező. Naplózáshoz és
                kivételüzenetek kontextusához használja a rendszer.
            name (str): A kategória neve. Kötelező. Egyedi mező esetén ütközés
                integritási hibát okozhat.
            description (str): A kategória leírása. Kötelező.
            created_by (UUID | None): A létrehozó felhasználó azonosítója.
                Opcionális; `None` esetén nincs explicit létrehozó rögzítve.

        Returns:
            UUID: Az újonnan létrehozott `PostCategory` rekord azonosítója.

        Raises:
            DatabaseRecordError: Ha integritási szabály sérül (például
                egyedi kulcs ütközés) a mentés során.
            DatabaseError: Egyéb, nem integritás jellegű SQLAlchemy adatbázis-
                hibák esetén.

        Example:
            >>> from uuid import UUID
            >>> try:
            ...     category_id = CreatePostCategory(
            ...         ip="203.0.113.10",
            ...         name="Tech",
            ...         description="Technológiai témák",
            ...         created_by=UUID("12345678-1234-5678-1234-567812345678"),
            ...     )
            ...     print(category_id)
            ... except DatabaseRecordError as e:
            ...     print(f"Integritási hiba: {e}")
            ... except DatabaseError as e:
            ...     print(f"Adatbázishiba: {e}")
    """

    # type: ignore[misc]
    def __new__(cls, ip: str, name: str, description: str, created_by: UUID | None):
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    new_category = PostCategory(
                        name=name,
                        description=description,
                        created_by=created_by
                    )
                    Session.add(new_category)
                    Session.flush()
                    logger.info(ip, {"category_id": str(new_category.id)}, "Bejegyzés kategória létrehozva.")
                    return new_category.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen kategória létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a kategória létrehozásakor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
