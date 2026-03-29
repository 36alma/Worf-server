import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import task_model


class ModifyTask:
    def __new__(
        cls,
        ip: str,
        task_id: UUID,
        summary: str | None = None,
        description: str | None = None,
        task_type: task_model.TaskType | None = None,
        status: task_model.TaskStatus | None = None,
        priority: task_model.TaskPriority | None = None,
        assignee_id: UUID | None = None,
        reporter_id: UUID | None = None,
        group_id: UUID | None = None,
        story_points: int | None = None,
        due_at: datetime.datetime | None = None,
        started_at: datetime.datetime | None = None,
        completed_at: datetime.datetime | None = None,
        is_archived: bool | None = None,
    ) -> list[str] | None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(task_model.Task).filter(task_model.Task.id == task_id).first()
                    if db_task is None:
                        return None

                    changes: list[str] = []
                    if isinstance(summary, str):
                        db_task.summary = summary
                        changes.append("summary")
                    if isinstance(description, str):
                        db_task.description = description
                        changes.append("description")
                    if isinstance(task_type, task_model.TaskType):
                        db_task.task_type = task_type
                        changes.append("task_type")
                    if isinstance(status, task_model.TaskStatus):
                        db_task.status = status
                        changes.append("status")
                    if isinstance(priority, task_model.TaskPriority):
                        db_task.priority = priority
                        changes.append("priority")
                    if isinstance(assignee_id, UUID):
                        db_task.assignee_id = assignee_id
                        changes.append("assignee_id")
                    if isinstance(reporter_id, UUID):
                        db_task.reporter_id = reporter_id
                        changes.append("reporter_id")
                    if isinstance(group_id, UUID):
                        db_task.group_id = group_id
                        changes.append("group_id")
                    if isinstance(story_points, int):
                        db_task.story_points = story_points
                        changes.append("story_points")
                    if isinstance(due_at, datetime.datetime):
                        db_task.due_at = due_at
                        changes.append("due_at")
                    if isinstance(started_at, datetime.datetime):
                        db_task.started_at = started_at
                        changes.append("started_at")
                    if isinstance(completed_at, datetime.datetime):
                        db_task.completed_at = completed_at
                        changes.append("completed_at")
                    if isinstance(is_archived, bool):
                        db_task.is_archived = is_archived
                        changes.append("is_archived")

                    if changes:
                        db_task.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(ip=ip, e=f"(TASK_ID:{task_id}) Task módosítva. Változások: {', '.join(changes)}")
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=f"(TASK_ID:{task_id}) Sikertelen task módosítás: integritási szabály sérül. {exc}",
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message=f"(TASK_ID:{task_id}) Váratlan adatbázishiba task módosításakor: {exc}")
