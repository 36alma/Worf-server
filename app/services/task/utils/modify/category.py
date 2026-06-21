import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import task_category


class ModifyTaskCategory:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        task_category_id: UUID,
        name: str | None = None,
        description: str | None = None,
        color: str | None = None,
        is_global: bool | None = None,
        group_id: UUID | None = None,
    ) -> list[str] | None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_category = (
                        Session.query(task_category.TaskCategory)
                        .filter(task_category.TaskCategory.id == task_category_id)
                        .first()
                    )
                    if db_category is None:
                        return None

                    changes: list[str] = []
                    if isinstance(name, str):
                        db_category.name = name
                        changes.append("name")
                    if isinstance(description, str):
                        db_category.description = description
                        changes.append("description")
                    if isinstance(color, str):
                        db_category.color = color
                        changes.append("color")
                    if isinstance(is_global, bool):
                        db_category.is_global = is_global
                        changes.append("is_global")
                    if isinstance(group_id, UUID):
                        db_category.group_id = group_id
                        changes.append("group_id")

                    if changes:
                        db_category.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(
                            ip=ip,
                            e=(
                                f"(TASK_CATEGORY_ID:{task_category_id}) Task kategória módosítva. "
                                f"Változások: {', '.join(changes)}"
                            ),
                        )
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=(
                    f"(TASK_CATEGORY_ID:{task_category_id}) "
                    f"Sikertelen task kategória módosítás: integritási szabály sérül. {exc}"
                ),
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=f"(TASK_CATEGORY_ID:{task_category_id}) Váratlan adatbázishiba task kategória módosításkor: {exc}",
            )
