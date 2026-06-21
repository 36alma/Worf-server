from uuid import UUID
from models.post.post_category import PostCategory
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from core import DatabaseRecordError, DatabaseError,logger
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

    def __new__(cls,ip:str,name:str,description:str,created_by:UUID|None):  # type: ignore[misc]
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
                    if not isinstance(new_category.id, UUID):
                        raise DatabaseError(
                            ip=ip,
                            message=(
                                "A bejegyzés kategória létrehozása után nem keletkezett "
                                f"érvényes azonosító. (NAME:{name})"
                            ),
                        )
                    logger.info(ip=ip,e=f"Bejegyzés kategória létrehozva: {new_category.id}")
                    return new_category.id
        except IntegrityError as exc:
            raise DatabaseRecordError(ip=ip,message=f"Sikertelen kategória létrehozás: integritási szabály sérül. {exc}")
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip,message=f"Váratlan adatbázishiba a kategória létrehozásakor: {exc}")
