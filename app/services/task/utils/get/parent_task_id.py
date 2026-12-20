from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import task_model


class GetTaskParentTaskID:
    """Task `parent_task_id` mezőjének lekérdezése task azonosító alapján."""

    def __new__(cls, ip: str, task_id: UUID) -> UUID | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task:
                        return db_task.parent_task_id
                    raise RecordNotFoundError(
                        ip=ip, message="Task parent_task_id not found.", extra={"task_id":task_id})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Unexpected database error while fetching task parent_task_id.",
                extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)})
