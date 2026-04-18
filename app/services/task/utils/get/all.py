from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import task_model
from datetime import datetime

class GetAllTaskParameter:
    def __new__(cls, ip: str, task_id: UUID) -> dict[str,UUID | str | int | datetime | bool | None]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_task = Session.query(task_model.Task).filter(task_model.Task.id == task_id).first()
                    if db_task is None:
                        raise RecordNotFoundError(ip=ip, message=f"(TASK_ID:{task_id}) Task nem található.")

                    return {
                        "id": db_task.id,
                        "issue_key": db_task.issue_key,
                        "summary": db_task.summary,
                        "description": db_task.description,
                        "task_type": db_task.task_type.value,
                        "status": db_task.status.value,
                        "priority": db_task.priority.value,
                        "story_points": db_task.story_points,
                        "due_at": db_task.due_at,
                        "started_at": db_task.started_at,
                        "completed_at": db_task.completed_at,
                        "is_archived": db_task.is_archived,
                        "reporter_id": db_task.reporter_id,
                        "assignee_id": db_task.assignee_id,
                        "group_id": db_task.group_id,
                        "parent_task_id": db_task.parent_task_id,
                        "created_at": db_task.created_at,
                        "updated_at": db_task.updated_at,
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=f"(TASK_ID:{task_id}) Váratlan adatbázishiba task lekérdezésekor: {exc}",
                )
