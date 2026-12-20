import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, ValidationError, config, logger
from db.session import SessionLocal
from models import SprintStatus, TaskSprintModel, task_history_model, task_model


_FIELD_SPECS: list[tuple[str, type, bool]] = [
    ("summary", str, True),
    ("description", str, True),
    ("task_type", task_model.TaskType, True),
    ("status", task_model.TaskStatus, True),
    ("priority", task_model.TaskPriority, True),
    ("assignee_id", UUID, True),
    ("reporter_id", UUID, True),
    ("group_id", UUID, False),
    ("story_points", int, True),
    ("due_at", datetime.datetime, True),
    ("started_at", datetime.datetime, True),
    ("completed_at", datetime.datetime, True),
    ("is_archived", bool, True),
]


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
            "sprint_id": task_history_model.TaskHistoryActionType.SPRINT_CHANGED,
            "parent_task_id": task_history_model.TaskHistoryActionType.PARENT_CHANGED,
        }
        return mapping.get(field_name, task_history_model.TaskHistoryActionType.SUMMARY_CHANGED)

    @classmethod
    def _build_history_row(cls, db_task, field_name: str, old_value: object, new_value: object, actor_user_id: UUID | None) -> task_history_model.TaskHistory:
        return task_history_model.TaskHistory(
            task_id=db_task.id,
            group_id=db_task.group_id,
            user_id=actor_user_id,
            action_type=cls._build_history_action(field_name),
            old_value=cls._serialize_history_value(old_value),
            new_value=cls._serialize_history_value(new_value),
        )

    @classmethod
    def _apply_sprint_change(
        cls, ip: str, session, db_task, sprint_id: UUID | None, unassign_sprint: bool,
        actor_user_id: UUID | None, changes: list[str],
        history_rows: list[task_history_model.TaskHistory],
    ) -> None:
        if unassign_sprint:
            if db_task.sprint_id is None:
                return
            old_sprint_id = db_task.sprint_id
            db_task.sprint_id = None
            changes.append("sprint_id")
            history_rows.append(cls._build_history_row(
                db_task, "sprint_id", old_sprint_id, None, actor_user_id))
            return

        if not isinstance(sprint_id, UUID) or db_task.sprint_id == sprint_id:
            return

        target_sprint = session.query(TaskSprintModel).filter(
            TaskSprintModel.id == sprint_id,
            TaskSprintModel.group_id == db_task.group_id,
        ).first()
        if target_sprint is None:
            raise RecordNotFoundError(
                ip=ip,
                message="A sprint nem található ebben a csoportban.",
                extra={"sprint_id": str(sprint_id), "group_id": str(db_task.group_id)},
            )
        if target_sprint.status == SprintStatus.CLOSED:
            raise ValidationError(
                ip=ip,
                message="Lezárt sprinthez nem rendelhető task.",
                extra={"sprint_id": str(sprint_id)},
            )
        old_sprint_id = db_task.sprint_id
        db_task.sprint_id = sprint_id
        changes.append("sprint_id")
        history_rows.append(cls._build_history_row(
            db_task, "sprint_id", old_sprint_id, sprint_id, actor_user_id))

    @classmethod
    def _apply_parent_change(
        cls, ip: str, session: OrmSession, db_task: task_model.Task,
        parent_task_id: UUID | None, unassign_parent: bool,
        actor_user_id: UUID | None, changes: list[str],
        history_rows: list[task_history_model.TaskHistory],
    ) -> None:
        if unassign_parent:
            if db_task.parent_task_id is None:
                return
            old_parent_id = db_task.parent_task_id
            db_task.parent_task_id = None
            changes.append("parent_task_id")
            history_rows.append(cls._build_history_row(
                db_task, "parent_task_id", old_parent_id, None, actor_user_id))
            return

        if not isinstance(parent_task_id, UUID) or db_task.parent_task_id == parent_task_id:
            return

        if parent_task_id == db_task.id:
            raise ValidationError(
                ip=ip, message="A task nem lehet saját maga szülője.", extra={"task_id": str(db_task.id)})

        parent = session.query(task_model.Task).filter(
            task_model.Task.id == parent_task_id,
            task_model.Task.group_id == db_task.group_id,
        ).first()
        if parent is None:
            raise RecordNotFoundError(
                ip=ip,
                message="A szülő task nem található ebben a csoportban.",
                extra={"parent_task_id": str(parent_task_id), "group_id": str(db_task.group_id)},
            )

        # Körkörös hivatkozás ellenőrzése: a leendő szülő ősei között nem lehet maga a task.
        seen: set[UUID] = {parent.id}
        ancestor_id = parent.parent_task_id
        while ancestor_id is not None and ancestor_id not in seen:
            if ancestor_id == db_task.id:
                raise ValidationError(
                    ip=ip,
                    message="Körkörös szülő-hivatkozás nem engedélyezett.",
                    extra={"task_id": str(db_task.id), "parent_task_id": str(parent_task_id)},
                )
            seen.add(ancestor_id)
            ancestor_id = session.query(task_model.Task.parent_task_id).filter(
                task_model.Task.id == ancestor_id).scalar()

        old_parent_id = db_task.parent_task_id
        db_task.parent_task_id = parent_task_id
        changes.append("parent_task_id")
        history_rows.append(cls._build_history_row(
            db_task, "parent_task_id", old_parent_id, parent_task_id, actor_user_id))

    @staticmethod
    def _process_field_changes(db_task, field_values: dict[str, object], actor_user_id: UUID | None) -> tuple[list[str], list[task_history_model.TaskHistory]]:
        changes: list[str] = []
        history_rows: list[task_history_model.TaskHistory] = []
        for field_name, field_type, with_history in _FIELD_SPECS:
            value = field_values[field_name]
            if isinstance(value, field_type):
                old_value = getattr(db_task, field_name)
                if old_value != value:
                    setattr(db_task, field_name, value)
                    changes.append(field_name)
                    if with_history:
                        history_rows.append(ModifyTask._build_history_row(db_task, field_name, old_value, value, actor_user_id))
        return changes, history_rows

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
        sprint_id: UUID | None = None,
        unassign_sprint: bool = False,
        parent_task_id: UUID | None = None,
        unassign_parent: bool = False,
        actor_user_id: UUID | None = None,
    ) -> list[str] | None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(task_model.Task).filter(task_model.Task.id == task_id).first()
                    if db_task is None:
                        return None

                    field_values = {
                        "summary": summary,
                        "description": description,
                        "task_type": task_type,
                        "status": status,
                        "priority": priority,
                        "assignee_id": assignee_id,
                        "reporter_id": reporter_id,
                        "group_id": group_id,
                        "story_points": story_points,
                        "due_at": due_at,
                        "started_at": started_at,
                        "completed_at": completed_at,
                        "is_archived": is_archived,
                    }

                    changes, history_rows = cls._process_field_changes(db_task, field_values, actor_user_id)
                    cls._apply_sprint_change(
                        ip=ip, session=Session, db_task=db_task, sprint_id=sprint_id,
                        unassign_sprint=unassign_sprint, actor_user_id=actor_user_id,
                        changes=changes, history_rows=history_rows)
                    cls._apply_parent_change(
                        ip=ip, session=Session, db_task=db_task, parent_task_id=parent_task_id,
                        unassign_parent=unassign_parent, actor_user_id=actor_user_id,
                        changes=changes, history_rows=history_rows)

                    if changes:
                        for history_row in history_rows:
                            Session.add(history_row)
                        db_task.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                        logger.info(ip, {"changes": changes, "task_id": str(task_id)}, "Task módosítva.")
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen task módosítás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba task módosításakor.",
                extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)},
            )
