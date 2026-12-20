from datetime import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import task_model


class GetTaskCompletedAt:
    """Task `completed_at` mezőjének lekérdezése task azonosító alapján."""

    def __new__(cls, ip: str, task_id: UUID) -> datetime | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task:
                        return db_task.completed_at
                    raise RecordNotFoundError(
                        ip=ip, message="Task completed_at not found.", extra={"task_id": str(task_id)})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Unexpected database error while fetching task completed_at.",
                extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)})
