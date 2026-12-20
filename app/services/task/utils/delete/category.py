from typing import Literal
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import task_category


class DeleteTaskCategory:
    def __new__(cls, ip: str, task_category_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_category = (
                        Session.query(task_category.TaskCategory)
                        .filter(task_category.TaskCategory.id == task_category_id)
                        .first()
                    )
                    if db_category is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Task kategória nem található.",
                            extra={"task_category_id": str(task_category_id)},
                        )
                    Session.delete(db_category)
                    logger.info(ip, {"task_category_id": str(task_category_id)}, "Task kategória törölve.")
                    return True
                except IntegrityError as exc:
                    raise DatabaseRecordError(
                        ip=ip,
                        message="Sikertelen task kategória törlés: integritási szabály sérül.",
                        extra={"error_type": type(exc).__name__, "task_category_id": str(task_category_id), "error_message": str(exc)},
                    )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message="Váratlan adatbázishiba task kategória törlésekor.",
                        extra={"error_type": type(exc).__name__, "task_category_id": str(task_category_id), "error_message": str(exc)},
                    )
