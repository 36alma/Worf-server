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
                        ip=ip, message=f"Task story_points not found for task_id={task_id}")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=f"Unexpected database error while fetching task story_points for task_id={task_id}: {exc}")
