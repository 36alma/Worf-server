import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import task_category


_FIELDS: list[tuple[str, type]] = [
    ("name", str),
    ("description", str),
    ("color", str),
    ("is_global", bool),
    ("group_id", UUID),
]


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

                    field_values = {
                        "name": name,
                        "description": description,
                        "color": color,
                        "is_global": is_global,
                        "group_id": group_id,
                    }

                    changes: list[str] = []
                    for field_name, field_type in _FIELDS:
                        value = field_values[field_name]
                        if isinstance(value, field_type):
                            setattr(db_category, field_name, value)
                            changes.append(field_name)

                    if changes:
                        db_category.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(
                            ip,
                            {"changes": changes, "task_category_id": str(task_category_id)},
                            "Task kategória módosítva.",
                        )
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen task kategória módosítás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "task_category_id": str(task_category_id), "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba task kategória módosításkor.",
                extra={"error_type": type(exc).__name__, "task_category_id": str(task_category_id), "error_message": str(exc)},
            )
