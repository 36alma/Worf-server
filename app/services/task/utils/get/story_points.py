from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import task_model


class GetTaskStoryPoints:
    """Task `story_points` mezőjének lekérdezése task azonosító alapján."""

    def __new__(cls, ip: str, task_id: UUID) -> int | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task:
                        return db_task.story_points
                    raise RecordNotFoundError(
                        ip=ip, message="Task story_points not found.", extra={"task_id": str(task_id)})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Unexpected database error while fetching task story_points.",
                extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)})
