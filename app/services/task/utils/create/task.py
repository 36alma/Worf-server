from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, ValidationError, logger
from db.session import SessionLocal
from models import SprintStatus, TaskSprintModel, task_history_model, task_model


class CreateTask:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        issue_key: str,
        summary: str,
        description: str | None,
        task_type: task_model.TaskType,
        status: task_model.TaskStatus,
        priority: task_model.TaskPriority,
        reporter_id: UUID | None,
        assignee_id: UUID | None,
        group_id: UUID | None,
        parent_task_id: UUID | None,
        story_points: int | None,
        actor_user_id: UUID | None,
        sprint_id: UUID | None = None,
    ) -> UUID:
        if not issue_key.strip():
            raise ValidationError(ip=ip, message="Az issue_key nem lehet üres.")
        if not summary.strip():
            raise ValidationError(ip=ip, message="A summary nem lehet üres.")
        if not isinstance(group_id, UUID):
            raise ValidationError(
                ip=ip, message="A task létrehozásához kötelező az érvényes group_id.")

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    if sprint_id is not None:
                        target_sprint = Session.query(TaskSprintModel).filter(
                            TaskSprintModel.id == sprint_id,
                            TaskSprintModel.group_id == group_id,
                        ).first()
                        if target_sprint is None:
                            raise RecordNotFoundError(
                                ip=ip,
                                message=(
                                    f"(SPRINT_ID:{sprint_id} GROUP_ID:{group_id}) "
                                    "A sprint nem található ebben a csoportban."
                                ),
                            )
                        if target_sprint.status == SprintStatus.CLOSED:
                            raise ValidationError(
                                ip=ip,
                                message=(
                                    f"(SPRINT_ID:{sprint_id}) Lezárt sprinthez nem "
                                    "rendelhető task."
                                ),
                            )

                    db_task = task_model.Task(
                        issue_key=issue_key.strip().upper(),
                        summary=summary.strip(),
                        description=description,
                        task_type=task_type,
                        status=status,
                        priority=priority,
                        reporter_id=reporter_id,
                        assignee_id=assignee_id,
                        group_id=group_id,
                        parent_task_id=parent_task_id,
                        story_points=story_points,
                        sprint_id=sprint_id,
                    )
                    Session.add(db_task)
                    Session.flush()
                    Session.add(
                        task_history_model.TaskHistory(
                            task_id=db_task.id,
                            group_id=group_id,
                            user_id=actor_user_id,
                            action_type=task_history_model.TaskHistoryActionType.CREATED,
                            old_value=None,
                            new_value=None,
                        )
                    )
                    logger.info(ip=ip, e=f"(TASK_ID:{db_task.id}) Task létrehozva.")
                    return db_task.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=f"Sikertelen task létrehozás: integritási szabály sérül. {exc}",
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message=f"Váratlan adatbázishiba task létrehozáskor: {exc}")
