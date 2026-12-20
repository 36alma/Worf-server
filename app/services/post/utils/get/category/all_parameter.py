import datetime
from uuid import UUID

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import post_category
from sqlalchemy.exc import SQLAlchemyError


_FILTER_SPECS = [
    ("post_category_id", UUID, "id", "eq"),
    ("name", str, "name", "ilike"),
    ("description", str, "description", "ilike"),
    ("created_by", UUID, "created_by", "eq"),
    ("created_at", datetime.datetime, "created_at", "eq"),
    ("created_at_from", datetime.datetime, "created_at", "gte"),
    ("created_at_to", datetime.datetime, "created_at", "lte"),
    ("updated_at", datetime.datetime, "updated_at", "eq"),
    ("updated_at_from", datetime.datetime, "updated_at", "gte"),
    ("updated_at_to", datetime.datetime, "updated_at", "lte"),
]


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

    @staticmethod
    def _build_filters(query, **params):
        for param_name, expected_type, model_field_name, op in _FILTER_SPECS:
            value = params.get(param_name)
            if not isinstance(value, expected_type):
                continue
            if op == "ilike" and not value.strip():
                continue
            model_attr = getattr(post_category.PostCategory, model_field_name)
            if op == "eq":
                query = query.filter(model_attr == value)
            elif op == "ilike":
                query = query.filter(model_attr.ilike(f"%{value.strip()}%"))
            elif op == "gte":
                query = query.filter(model_attr >= value)
            elif op == "lte":
                query = query.filter(model_attr <= value)
        return query

    def __new__(  # type: ignore[misc]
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
                query = Session.query(post_category.PostCategory)

                query = cls._build_filters(
                    query,
                    post_category_id=post_category_id,
                    name=name,
                    description=description,
                    created_by=created_by,
                    created_at=created_at,
                    created_at_from=created_at_from,
                    created_at_to=created_at_to,
                    updated_at=updated_at,
                    updated_at_from=updated_at_from,
                    updated_at_to=updated_at_to,
                )

                if order_desc:
                    query = query.order_by(post_category.PostCategory.created_at.desc())
                else:
                    query = query.order_by(post_category.PostCategory.created_at.asc())

                if isinstance(
                        offset, int) and offset > 0:  # pyright: ignore[reportUnnecessaryIsInstance]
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
                    extra={},
                )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba a kategóriák lekérdezésekor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
