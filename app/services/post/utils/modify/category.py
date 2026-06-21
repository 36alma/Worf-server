import datetime
from uuid import UUID
from db.session import SessionLocal
from core import (
    DatabaseError,
    RecordNotFoundError,
    DatabaseRecordError,
    MissingPrerequisites,
    logger,
    config,
)
from models import post_category
from sqlalchemy.exc import SQLAlchemyError, IntegrityError


class ModifyPostCategory:
    """
        Kategória mezőinek részleges frissítése.

        Fontos:
            Az osztály `__new__` metódust használ, ezért közvetlenül visszatér
            az eredménnyel (nem példányt ad vissza), pl.:
            `changes = ModifyPostCategory(...)`.

        Args:
            ip (str): A kérés forrás IP-címe (naplózáshoz és hibakontextushoz). Kötelező.
            post_category_id (UUID): A módosítandó kategória azonosítója. Kötelező.
            name (str | None, optional): Új kategórianév. Ha `str`, módosításra kerül.
                Alapértelmezett: `None` (nem módosul).
            description (str | None, optional): Új leírás. Ha `str`, módosításra kerül.
                Alapértelmezett: `None` (nem módosul).
            created_by (UUID | None, optional): Új létrehozó felhasználó azonosító.
                Ha `UUID`, módosításra kerül. Alapértelmezett: `None` (nem módosul).

        Returns:
            list[str]: A sikeresen módosított mezőkről szóló üzenetek listája.
                Üres lista akkor lehet, ha paraméter átadás történt, de egyik sem
                felelt meg a várt típusfeltételnek.

        Raises:
            MissingPrerequisites:
                Ha minden módosítható paraméter `None`
                (`name`, `description`, `created_by`).
            RecordNotFoundError:
                Ha a megadott `post_category_id` nem található.
            DatabaseRecordError:
                Integritási hiba esetén (pl. constraint sérülés).
            DatabaseError:
                Egyéb SQLAlchemy adatbázis-hiba esetén.
        """
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        post_category_id: UUID,
        name: str | None = None,
        description: str | None = None,
        created_by: UUID | None = None,
    ) -> list[str]:
        if name is None and description is None and created_by is None:
            raise MissingPrerequisites(
                ip=ip,
                message=(
                    "A kategória módosításához add meg a 'name', 'description' "
                    "vagy 'created_by' paramétert."
                ),
            )

        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_post_category = (
                        Session.query(post_category.PostCategory)
                        .filter(post_category.PostCategory.id == post_category_id)
                        .first()
                    )
                    if not db_post_category:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(POST_CATEGORY_ID:{post_category_id}) "
                                "Bejegyzés kategória nem található."
                            ),
                        )

                    modified: list[str] = []
                    if isinstance(name, str):  # pyright: ignore[reportUnnecessaryIsInstance]
                        db_post_category.name = name
                        modified.append("A kategória neve módosítása sikeres.")
                    if isinstance(description, str):  # pyright: ignore[reportUnnecessaryIsInstance]
                        db_post_category.description = description
                        modified.append("A kategória leírás módosítása sikeres.")
                    if isinstance(created_by, UUID):  # pyright: ignore[reportUnnecessaryIsInstance]
                        db_post_category.created_by = created_by
                        modified.append("A létrehozó azonosító módosítása sikeres.")

                    if modified:
                        db_post_category.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(
                            ip=ip,
                            e=(
                                f"(POST_CATEGORY_ID:{post_category_id}) "
                                f"Kategória módosítva. Változások: {', '.join(modified)}"
                            ),
                        )
                    return modified
                except IntegrityError as exc:
                    raise DatabaseRecordError(
                        ip=ip,
                        message=(
                            f"(POST_CATEGORY_ID:{post_category_id}) Sikertelen kategória "
                            f"módosítás: integritási szabály sérül. {exc}"
                        ),
                    )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message=(
                            f"(POST_CATEGORY_ID:{post_category_id}) Váratlan adatbázishiba "
                            f"a kategória módosításakor: {exc}"
                        ),
                    )
