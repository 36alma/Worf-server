from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import task_category
from datetime import datetime


class GetTaskCategory:
    """Task kategóriák lekérdezése opcionális szűrőfeltételekkel."""

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        task_category_id: UUID | None = None,
        group_id: UUID | None = None,
        is_global: bool | None = None,
        limit: int | None = None,
    ) -> list[dict[str, UUID | str | bool | datetime | None]]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    query = Session.query(task_category.TaskCategory)
                    if isinstance(task_category_id, UUID):
                        query = query.filter(task_category.TaskCategory.id == task_category_id)
                    if isinstance(group_id, UUID):
                        query = query.filter(task_category.TaskCategory.group_id == group_id)
                    if isinstance(is_global, bool):
                        query = query.filter(task_category.TaskCategory.is_global == is_global)
                    query = query.order_by(task_category.TaskCategory.created_at.desc())
                    if isinstance(limit, int) and limit > 0:
                        query = query.limit(limit)
                    db_categories = query.all()
                    if not db_categories:
                        raise RecordNotFoundError(ip=ip, message="Task kategória nem található.", extra={})
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba task kategória lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)})

        return [
            {
                "id": db_category.id,
                "name": db_category.name,
                "description": db_category.description,
                "color": db_category.color,
                "is_global": db_category.is_global,
                "group_id": db_category.group_id,
                "created_by": db_category.created_by,
                "created_at": db_category.created_at,
                "updated_at": db_category.updated_at,
            }
            for db_category in db_categories
        ]
