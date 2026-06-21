import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import task_history_model, task_model


class ModifyTask:
    @staticmethod
    def _serialize_history_value(value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, datetime.datetime):
            return value.isoformat()
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, bool):
            return "true" if value else "false"
        if hasattr(value, "value"):
            try:
                return str(cast(Any, value).value)
            except Exception:
                return str(value)
        return str(value)

    @staticmethod
    def _build_history_action(field_name: str) -> task_history_model.TaskHistoryActionType:
        mapping = {
            "status": task_history_model.TaskHistoryActionType.STATUS_CHANGED,
            "assignee_id": task_history_model.TaskHistoryActionType.ASSIGNEE_CHANGED,
            "reporter_id": task_history_model.TaskHistoryActionType.REPORTER_CHANGED,
            "summary": task_history_model.TaskHistoryActionType.SUMMARY_CHANGED,
            "description": task_history_model.TaskHistoryActionType.DESCRIPTION_CHANGED,
            "task_type": task_history_model.TaskHistoryActionType.TYPE_CHANGED,
            "priority": task_history_model.TaskHistoryActionType.PRIORITY_CHANGED,
            "story_points": task_history_model.TaskHistoryActionType.STORY_POINTS_CHANGED,
            "due_at": task_history_model.TaskHistoryActionType.DUE_AT_CHANGED,
            "started_at": task_history_model.TaskHistoryActionType.STARTED_AT_CHANGED,
            "completed_at": task_history_model.TaskHistoryActionType.COMPLETED_AT_CHANGED,
            "is_archived": task_history_model.TaskHistoryActionType.ARCHIVE_CHANGED,
        }
        return mapping.get(field_name, task_history_model.TaskHistoryActionType.SUMMARY_CHANGED)

    def __new__(  # type: ignore[misc]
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
        actor_user_id: UUID | None = None,
    ) -> list[str] | None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task is None:
                        return None

                    changes: list[str] = []
                    history_rows: list[task_history_model.TaskHistory] = []
                    if isinstance(summary, str):
                        old_value = db_task.summary
                        if old_value != summary:
                            db_task.summary = summary
                            changes.append("summary")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("summary"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(summary),
                                )
                            )
                    if isinstance(description, str):
                        old_value = db_task.description
                        if old_value != description:
                            db_task.description = description
                            changes.append("description")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("description"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(description),
                                )
                            )
                    if isinstance(task_type, task_model.TaskType):
                        old_value = db_task.task_type
                        if old_value != task_type:
                            db_task.task_type = task_type
                            changes.append("task_type")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("task_type"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(task_type),
                                )
                            )
                    if isinstance(status, task_model.TaskStatus):
                        old_value = db_task.status
                        if old_value != status:
                            db_task.status = status
                            changes.append("status")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("status"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(status),
                                )
                            )
                    if isinstance(priority, task_model.TaskPriority):
                        old_value = db_task.priority
                        if old_value != priority:
                            db_task.priority = priority
                            changes.append("priority")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("priority"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(priority),
                                )
                            )
                    if isinstance(assignee_id, UUID):
                        old_value = db_task.assignee_id
                        if old_value != assignee_id:
                            db_task.assignee_id = assignee_id
                            changes.append("assignee_id")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("assignee_id"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(assignee_id),
                                )
                            )
                    if isinstance(reporter_id, UUID):
                        old_value = db_task.reporter_id
                        if old_value != reporter_id:
                            db_task.reporter_id = reporter_id
                            changes.append("reporter_id")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("reporter_id"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(reporter_id),
                                )
                            )
                    if isinstance(group_id, UUID):
                        old_value = db_task.group_id
                        if old_value != group_id:
                            db_task.group_id = group_id
                            changes.append("group_id")
                    if isinstance(story_points, int):
                        old_value = db_task.story_points
                        if old_value != story_points:
                            db_task.story_points = story_points
                            changes.append("story_points")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("story_points"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(story_points),
                                )
                            )
                    if isinstance(due_at, datetime.datetime):
                        old_value = db_task.due_at
                        if old_value != due_at:
                            db_task.due_at = due_at
                            changes.append("due_at")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("due_at"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(due_at),
                                )
                            )
                    if isinstance(started_at, datetime.datetime):
                        old_value = db_task.started_at
                        if old_value != started_at:
                            db_task.started_at = started_at
                            changes.append("started_at")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("started_at"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(started_at),
                                )
                            )
                    if isinstance(completed_at, datetime.datetime):
                        old_value = db_task.completed_at
                        if old_value != completed_at:
                            db_task.completed_at = completed_at
                            changes.append("completed_at")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("completed_at"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(completed_at),
                                )
                            )
                    if isinstance(is_archived, bool):
                        old_value = db_task.is_archived
                        if old_value != is_archived:
                            db_task.is_archived = is_archived
                            changes.append("is_archived")
                            history_rows.append(
                                task_history_model.TaskHistory(
                                    task_id=db_task.id,
                                    group_id=db_task.group_id,
                                    user_id=actor_user_id,
                                    action_type=cls._build_history_action("is_archived"),
                                    old_value=cls._serialize_history_value(old_value),
                                    new_value=cls._serialize_history_value(is_archived),
                                )
                            )

                    if changes:
                        for history_row in history_rows:
                            Session.add(history_row)
                        db_task.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(
                            ip=ip, e=f"(TASK_ID:{task_id}) Task módosítva. Változások: {
                                ', '.join(changes)}")
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=f"(TASK_ID:{task_id}) Sikertelen task módosítás: integritási szabály sérül. {exc}",
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(TASK_ID:{task_id}) Váratlan adatbázishiba task módosításakor: {exc}")
