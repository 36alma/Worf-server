import datetime
from uuid import UUID

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import post_category
from sqlalchemy.exc import SQLAlchemyError


class GetPostCategory:
    """
    Post kategóriák lekérdezése opcionális szűrőparaméterekkel.

    Args:
        ip (str): A hívás forrás IP-címe a hibalogok kontextusához.
        post_category_id (UUID | None): Kategória azonosító szerinti szűrés.
        name (str | None): Kategórianév részleges keresése (`ILIKE`).
        description (str | None): Leírás részleges keresése (`ILIKE`).
        created_by (UUID | None): Létrehozó felhasználó szerinti szűrés.
        created_at (datetime.datetime | None): Pontos létrehozási idő szerinti szűrés.
        created_at_from (datetime.datetime | None): Létrehozási idő intervallum alsó határa.
        created_at_to (datetime.datetime | None): Létrehozási idő intervallum felső határa.
        updated_at (datetime.datetime | None): Pontos módosítási idő szerinti szűrés.
        updated_at_from (datetime.datetime | None): Módosítási idő intervallum alsó határa.
        updated_at_to (datetime.datetime | None): Módosítási idő intervallum felső határa.
        order_desc (bool): `True` esetén legfrissebb rekordok elöl (created_at DESC).
        limit (int | None): Maximum visszaadott elemszám.
        offset (int): Eltolás lapozáshoz.

    Returns:
        list[post_category.PostCategory]: A feltételeknek megfelelő kategóriák listája.

    Raises:
        RecordNotFoundError: Ha nincs találat a megadott szűrőkre.
        DatabaseError: Ha SQLAlchemy adatbázishiba történik.
    """

    def __new__(
        cls,
        ip: str,
        post_category_id: UUID | None = None,
        name: str | None = None,
        description: str | None = None,
        created_by: UUID | None = None,
        created_at: datetime.datetime | None = None,
        created_at_from: datetime.datetime | None = None,
        created_at_to: datetime.datetime | None = None,
        updated_at: datetime.datetime | None = None,
        updated_at_from: datetime.datetime | None = None,
        updated_at_to: datetime.datetime | None = None,
        order_desc: bool = True,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[post_category.PostCategory]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    query = Session.query(post_category.PostCategory)

                    if isinstance(post_category_id, UUID):
                        query = query.filter(post_category.PostCategory.id == post_category_id)
                    if isinstance(name, str) and name.strip():
                        query = query.filter(post_category.PostCategory.name.ilike(f"%{name.strip()}%"))
                    if isinstance(description, str) and description.strip():
                        query = query.filter(
                            post_category.PostCategory.description.ilike(f"%{description.strip()}%")
                        )
                    if isinstance(created_by, UUID):
                        query = query.filter(post_category.PostCategory.created_by == created_by)
                    if isinstance(created_at, datetime.datetime):
                        query = query.filter(post_category.PostCategory.created_at == created_at)
                    if isinstance(created_at_from, datetime.datetime):
                        query = query.filter(post_category.PostCategory.created_at >= created_at_from)
                    if isinstance(created_at_to, datetime.datetime):
                        query = query.filter(post_category.PostCategory.created_at <= created_at_to)
                    if isinstance(updated_at, datetime.datetime):
                        query = query.filter(post_category.PostCategory.updated_at == updated_at)
                    if isinstance(updated_at_from, datetime.datetime):
                        query = query.filter(post_category.PostCategory.updated_at >= updated_at_from)
                    if isinstance(updated_at_to, datetime.datetime):
                        query = query.filter(post_category.PostCategory.updated_at <= updated_at_to)

                    if order_desc:
                        query = query.order_by(post_category.PostCategory.created_at.desc())
                    else:
                        query = query.order_by(post_category.PostCategory.created_at.asc())

                    if isinstance(offset, int) and offset > 0:  # pyright: ignore[reportUnnecessaryIsInstance]
                        query = query.offset(offset)
                    if isinstance(limit, int) and limit > 0:
                        query = query.limit(limit)

                    db_post_categories = query.all()
                    if db_post_categories:
                        return db_post_categories

                    raise RecordNotFoundError(
                        ip=ip,
                        message=(
                            "Nincs található bejegyzés kategória a megadott "
                            "szűrőfeltételek alapján."
                        ),
                    )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=f"Váratlan adatbázishiba a kategóriák lekérdezésekor: {exc}",
            )
