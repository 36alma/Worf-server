from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import task_category


class CreateTaskCategory:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        name: str,
        description: str | None,
        color: str | None,
        is_global: bool,
        group_id: UUID | None,
        created_by: UUID | None,
    ) -> UUID:
        if not name.strip():
            raise ValidationError(ip=ip, message="A kategória neve nem lehet üres.", extra={})

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_category = task_category.TaskCategory(
                        name=name.strip(),
                        description=description,
                        color=color.strip() if isinstance(color, str) else "#2563EB",
                        is_global=is_global,
                        group_id=group_id,
                        created_by=created_by,
                    )
                    Session.add(db_category)
                    logger.info(ip, {"category_id": str(db_category.id)}, "Task kategória létrehozva.")
                    return db_category.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen task kategória létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba task kategória létrehozásakor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
