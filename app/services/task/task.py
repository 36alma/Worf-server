from typing import Any, Literal, Optional, cast
from uuid import UUID
import math
import asyncio
from enum import Enum

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, PermissionDeniedError, RecordNotFoundError, ValidationError
from db.session import SessionLocal
from models import SprintStatus, TaskSprintModel, task_category, task_comment_model, task_model
from services.task.utils.create.category import CreateTaskCategory
from services.task.utils.create.comment import CreateTaskComment
from services.task.utils.create.task import CreateTask
from services.task.utils.delete.category import DeleteTaskCategory
from services.task.utils.delete.comment import DeleteTaskComment
from services.task.utils.delete.task import DeleteTask
from services.task.utils.get.all import GetAllTaskParameter
from services.task.utils.get.panel_all import ListTaskPanelAll
from services.task.utils.get.category.all_parameter import GetTaskCategory
from services.task.utils.get.comment.all_from_task_id import GetTaskCommentsByTaskID
from services.task.utils.get.history.all_from_task_id import GetTaskHistoryByTaskID
from services.task.utils.modify.category import ModifyTaskCategory
from services.task.utils.modify.comment import ModifyTaskComment
from services.task.utils.modify.task import ModifyTask
from services.notifiers import Notifiers
from conf.notifiers.structures.group.newtaskassigned import NewTaskAssigned
from conf.notifiers.structures.group.taskstatuschanged import TaskStatusChanged
from conf.notifiers.structures.group.taskprioritychanged import TaskPriorityChanged
from conf.notifiers.structures.group.taskdueatchanged import TaskDueAtChanged
from conf.notifiers.structures.group.taskdone import TaskDone
from conf.notifiers.structures.group.tasknewcomment import TaskNewComment
from conf.notifiers.structures.group.taskdeleted import TaskDeleted
from services.group.utils.get.group_name import GetGroupName
from services.user.utils.get.user_fullname import GetUserFullName
from datetime import datetime


class TaskServices:
    @staticmethod
    def _canonical_enum_token(value: str) -> str:
        return "".join(char for char in value.upper() if char.isalnum())

    @classmethod
    def _parse_enum_value(cls, ip: str, raw_value: str,
                          enum_cls: type[Enum], field_name: str) -> Enum:
        canonical_input = cls._canonical_enum_token(raw_value)
        for member in enum_cls:
            if (
                cls._canonical_enum_token(member.name) == canonical_input
                or cls._canonical_enum_token(str(member.value)) == canonical_input
            ):
                return member

        allowed_values = ", ".join(str(member.value) for member in enum_cls)
        raise ValidationError(
            ip=ip,
            message=f"Érvénytelen {field_name} érték. Megengedett értékek: {allowed_values}.",
            extra={"raw_value": str(raw_value)},
        )

    @staticmethod
    def _ensure_task_belongs_to_group(ip: str, task_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_task = (
                        Session.query(task_model.Task.id)
                        .filter(
                            task_model.Task.id == task_id,
                            task_model.Task.group_id == group_id,
                        )
                        .first()
                    )
                    if db_task is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A task nem található ebben a csoportban.",
                            extra={"task_id": str(task_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a task-csoport kapcsolat ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "task_id": str(task_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @staticmethod
    def _ensure_task_comment_belongs_to_group(
            ip: str, task_comment_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_comment = (
                        Session.query(task_comment_model.TaskComment.id)
                        .join(task_model.Task, task_model.Task.id == task_comment_model.TaskComment.task_id)
                        .filter(
                            task_comment_model.TaskComment.id == task_comment_id,
                            task_model.Task.group_id == group_id,
                        )
                        .first()
                    )
                    if db_comment is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A komment nem található ebben a csoportban.",
                            extra={"task_comment_id": str(task_comment_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a komment-csoport kapcsolat ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "task_comment_id": str(task_comment_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @classmethod
    def _to_task_type(cls, ip: str, task_type: str | task_model.TaskType) -> task_model.TaskType:
        if isinstance(task_type, task_model.TaskType):
            return task_type
        parsed = cls._parse_enum_value(
            ip=ip,
            raw_value=task_type,
            enum_cls=task_model.TaskType,
            field_name="task_type")
        return cast(task_model.TaskType, parsed)

    @classmethod
    def _to_task_status(cls, ip: str, status: str | task_model.TaskStatus) -> task_model.TaskStatus:
        if isinstance(status, task_model.TaskStatus):
            return status
        parsed = cls._parse_enum_value(
            ip=ip,
            raw_value=status,
            enum_cls=task_model.TaskStatus,
            field_name="status")
        return cast(task_model.TaskStatus, parsed)

    @classmethod
    def _to_task_priority(cls, ip: str, priority: str |
                          task_model.TaskPriority) -> task_model.TaskPriority:
        if isinstance(priority, task_model.TaskPriority):
            return priority
        parsed = cls._parse_enum_value(
            ip=ip,
            raw_value=priority,
            enum_cls=task_model.TaskPriority,
            field_name="priority")
        return cast(task_model.TaskPriority, parsed)

    @classmethod
    def create_task(
        cls,
        ip: str,
        issue_key: str,
        summary: str,
        description: str | None = None,
        task_type: str | task_model.TaskType = task_model.TaskType.TASK,
        status: str | task_model.TaskStatus = task_model.TaskStatus.TODO,
        priority: str | task_model.TaskPriority = task_model.TaskPriority.MEDIUM,
        reporter_id: UUID | None = None,
        assignee_id: UUID | None = None,
        group_id: UUID | None = None,
        parent_task_id: UUID | None = None,
        story_points: int | None = None,
        sprint_id: UUID | None = None,
        actor_user_id: UUID | None = None,
    ) -> UUID:
        task_id = CreateTask(
            ip=ip,
            issue_key=issue_key,
            summary=summary,
            description=description,
            task_type=cls._to_task_type(ip=ip, task_type=task_type),
            status=cls._to_task_status(ip=ip, status=status),
            priority=cls._to_task_priority(ip=ip, priority=priority),
            reporter_id=reporter_id,
            assignee_id=assignee_id,
            group_id=group_id,
            parent_task_id=parent_task_id,
            story_points=story_points,
            sprint_id=sprint_id,
            actor_user_id=actor_user_id,
        )
        cls.__send_new_task_assigned_notification(
            ip=ip,
            task_id=task_id,
            actor_user_id=actor_user_id,
            assignee_id=assignee_id,
            summary=summary,
            group_id=group_id,
            reporter_id=reporter_id,
            priority=priority,
        )
        return task_id

    @classmethod
    def modify_task(
        cls,
        ip: str,
        task_id: UUID,
        group_id: UUID,
        summary: str | None = None,
        description: str | None = None,
        task_type: str | task_model.TaskType | None = None,
        status: str | task_model.TaskStatus | None = None,
        priority: str | task_model.TaskPriority | None = None,
        assignee_id: UUID | None = None,
        reporter_id: UUID | None = None,
        story_points: int | None = None,
        due_at: Optional[datetime] = None,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        is_archived: bool | None = None,
        sprint_id: UUID | None = None,
        unassign_sprint: bool = False,
        parent_task_id: UUID | None = None,
        unassign_parent: bool = False,
        actor_user_id: UUID | None = None,
    ) -> list[str] | None:
        _task_type = cls._to_task_type(
            ip=ip, task_type=task_type) if task_type is not None else None
        _status = cls._to_task_status(ip=ip, status=status) if status is not None else None
        _priority = cls._to_task_priority(
            ip=ip, priority=priority) if priority is not None else None
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        old_task = cls._get_task_data(ip=ip, task_id=task_id)
        changes = ModifyTask(
            ip=ip,
            task_id=task_id,
            summary=summary,
            description=description,
            task_type=_task_type,
            status=_status,
            priority=_priority,
            assignee_id=assignee_id,
            reporter_id=reporter_id,
            group_id=group_id,
            story_points=story_points,
            due_at=due_at,
            started_at=started_at,
            completed_at=completed_at,
            is_archived=is_archived,
            sprint_id=sprint_id,
            unassign_sprint=unassign_sprint,
            parent_task_id=parent_task_id,
            unassign_parent=unassign_parent,
            actor_user_id=actor_user_id,
        )
        if changes:
            cls.__send_task_modify_notifications(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                changes=changes,
                old_task=old_task,
                new_status=_status,
                new_priority=_priority,
                new_due_at=due_at,
                new_completed_at=completed_at,
                actor_user_id=actor_user_id,
            )
        return changes

    @classmethod
    def delete_task(cls, ip: str, task_id: UUID, group_id: UUID) -> Literal[True] | None:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        old_task = cls._get_task_data(ip=ip, task_id=task_id)
        result = DeleteTask(ip=ip, task_id=task_id)
        if result:
            cls.__send_task_deleted_notification(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                old_task=old_task,
                actor_user_id=None,
            )
        return result

    @classmethod
    def get_task(cls, ip: str, task_id: UUID, group_id: UUID) -> dict[str, Any]:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        return GetAllTaskParameter(ip=ip, task_id=task_id)

    @staticmethod
    def _validate_task_panel_params(
        ip: str, page_number: int, load_task_number: int,
        sprint_id: UUID | None, backlog_only: bool,
    ) -> None:
        if page_number <= 0:
            raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
        if load_task_number <= 0:
            raise ValidationError(ip=ip, message="A betöltési méret legalább 1 kell legyen.", extra={})
        if load_task_number > 100:
            raise ValidationError(ip=ip, message="Egy oldalon legfeljebb 100 task kérhető.", extra={})
        if backlog_only and sprint_id is not None:
            raise ValidationError(
                ip=ip, message="A sprint_id és backlog_only mező egyszerre nem használható.", extra={})

    @staticmethod
    def _build_task_panel_filters(
        group_id: UUID, user_id: UUID,
        scope: Literal["all", "assigned_to_me", "reported_by_me"],
        sprint_id: UUID | None, backlog_only: bool, include_archived: bool = False,
    ):
        if scope == "assigned_to_me":
            filters = and_(
                task_model.Task.group_id == group_id,
                task_model.Task.assignee_id == user_id)
        elif scope == "reported_by_me":
            filters = and_(
                task_model.Task.group_id == group_id,
                task_model.Task.reporter_id == user_id)
        else:
            filters = task_model.Task.group_id == group_id

        if not include_archived:
            # Alapból nem kerulnek be az archivalt task-ok (pl. lezart sprintbol
            # automatikusan archivalt DONE task-ok) - csak explicit keresre.
            filters = and_(filters, task_model.Task.is_archived.is_(False))

        if backlog_only:
            # Backlog: nincs sprintje, vagy a sprintje meg nem indult el (PLANNED),
            # vagy fut (ACTIVE) - csak a mar lezart (CLOSED) sprintekhez kotott
            # (ilyenkor mindig DONE) task-ok maradnak ki.
            non_closed_sprint_ids = (
                select(TaskSprintModel.id)
                .where(
                    TaskSprintModel.group_id == group_id,
                    TaskSprintModel.status != SprintStatus.CLOSED,
                )
            )
            return and_(filters, or_(
                task_model.Task.sprint_id.is_(None),
                task_model.Task.sprint_id.in_(non_closed_sprint_ids),
            ))
        if sprint_id is not None:
            return and_(filters, task_model.Task.sprint_id == sprint_id)
        return filters

    @classmethod
    def get_task_panel(
        cls,
        ip: str,
        user_id: UUID,
        group_id: UUID,
        page_number: int,
        load_task_number: int,
        scope: Literal["all", "assigned_to_me", "reported_by_me"] = "all",
        sprint_id: UUID | None = None,
        backlog_only: bool = False,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        cls._validate_task_panel_params(
            ip=ip, page_number=page_number, load_task_number=load_task_number,
            sprint_id=sprint_id, backlog_only=backlog_only)
        filters = cls._build_task_panel_filters(
            group_id=group_id, user_id=user_id, scope=scope,
            sprint_id=sprint_id, backlog_only=backlog_only, include_archived=include_archived)

        offset = (page_number - 1) * load_task_number
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    total_tasks = Session.query(task_model.Task).where(filters).count()
                    if total_tasks == 0:
                        raise RecordNotFoundError(
                            ip=ip, message="Nincs elérhető task ehhez a lekérdezéshez.", extra={})

                    total_pages = math.ceil(total_tasks / load_task_number)
                    if page_number > total_pages:
                        raise RecordNotFoundError(ip=ip, message="A megadott oldalon nincs task.", extra={})

                    db_task_ids = (
                        Session.query(task_model.Task.id)
                        .where(filters)
                        .order_by(task_model.Task.created_at.desc())
                        .limit(load_task_number)
                        .offset(offset)
                        .all()
                    )
                    task_ids = [row[0] for row in db_task_ids]
            except SQLAlchemyError as exc:
                raise DatabaseError(ip=ip, message="Hiba a task panel lekérdezése közben.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})

        return {
            "tasks": [GetAllTaskParameter(ip=ip, task_id=task_id) for task_id in task_ids],
            "total_tasks": total_tasks,
            "total_pages": total_pages,
            "current_page": page_number,
        }

    @classmethod
    def get_task_panel_all(
        cls,
        ip: str,
        user_id: UUID,
        page_number: int,
        load_number: int,
        scope: Literal["all", "assigned_to_me", "reported_by_me"] = "assigned_to_me",
        include_archived: bool = False,
        exclude_done: bool = False,
        overdue_only: bool = False,
    ) -> dict[str, Any]:
        return ListTaskPanelAll(
            ip=ip, user_id=user_id, page_number=page_number, load_number=load_number, scope=scope,
            include_archived=include_archived, exclude_done=exclude_done, overdue_only=overdue_only)

    @classmethod
    def create_task_category(
        cls,
        ip: str,
        name: str,
        description: str | None = None,
        color: str = "#2563EB",
        is_global: bool = False,
        group_id: UUID | None = None,
        created_by: UUID | None = None,
    ) -> UUID:
        if not isinstance(group_id, UUID):
            raise ValidationError(ip=ip, message="Task kategóriához kötelező az érvényes group_id.", extra={})
        return CreateTaskCategory(
            ip=ip,
            name=name,
            description=description,
            color=color,
            is_global=False if is_global is not False else is_global,
            group_id=group_id,
            created_by=created_by,
        )

    @classmethod
    def modify_task_category(
        cls,
        ip: str,
        task_category_id: UUID,
        group_id: UUID,
        name: str | None = None,
        description: str | None = None,
        color: str | None = None,
        is_global: bool | None = None,
        task_group_id: UUID | None = None,
    ) -> list[str] | None:
        cls._ensure_category_belongs_to_group(ip=ip, task_category_id=task_category_id, group_id=group_id)
        if isinstance(task_group_id, UUID) and task_group_id != group_id:
            raise PermissionDeniedError(
                ip=ip, message="A kategória nem vihető át másik csoportba.",
                extra={"task_category_id": str(task_category_id), "group_id": str(group_id)})
        return ModifyTaskCategory(
            ip=ip,
            task_category_id=task_category_id,
            name=name,
            description=description,
            color=color,
            is_global=False if isinstance(is_global, bool) else is_global,
            group_id=group_id,
        )

    @staticmethod
    def _ensure_category_belongs_to_group(ip: str, task_category_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_category = (
                        Session.query(task_category.TaskCategory.id)
                        .filter(
                            task_category.TaskCategory.id == task_category_id,
                            task_category.TaskCategory.group_id == group_id,
                        )
                        .first()
                    )
                    if db_category is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A task kategória nem található ebben a csoportban.",
                            extra={"task_category_id": str(task_category_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a kategória-csoport kapcsolat ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "task_category_id": str(task_category_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @classmethod
    def delete_task_category(cls, ip: str, task_category_id: UUID,
                             group_id: UUID) -> Literal[True] | None:
        cls._ensure_category_belongs_to_group(ip=ip, task_category_id=task_category_id, group_id=group_id)
        return DeleteTaskCategory(ip=ip, task_category_id=task_category_id)

    @classmethod
    def get_task_category(
        cls,
        ip: str,
        task_category_id: UUID | None = None,
        group_id: UUID | None = None,
        is_global: bool | None = None,
        limit: int | None = None,
    ) -> list[dict[str, UUID | str | bool | datetime | None]]:
        effective_limit = min(limit or 50, 200)  # SECURITY FIX: VULN-010
        return GetTaskCategory(
            ip=ip,
            task_category_id=task_category_id,
            group_id=group_id,
            is_global=False,
            limit=effective_limit,
        )

    @classmethod
    def create_task_comment(
        cls,
        ip: str,
        task_id: UUID,
        group_id: UUID,
        author_id: UUID | None,
        comment: str,
    ) -> UUID:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        task_data = cls._get_task_data(ip=ip, task_id=task_id)
        comment_id = CreateTaskComment(ip=ip, task_id=task_id, author_id=author_id, comment=comment)
        cls.__send_task_new_comment_notification(
            ip=ip,
            task_id=task_id,
            group_id=group_id,
            task_data=task_data,
            author_id=author_id,
            comment=comment,
        )
        return comment_id

    @classmethod
    def modify_task_comment(
        cls,
        ip: str,
        task_comment_id: UUID,
        group_id: UUID,
        comment: str,
    ) -> list[str] | None:
        cls._ensure_task_comment_belongs_to_group(
            ip=ip, task_comment_id=task_comment_id, group_id=group_id)
        return ModifyTaskComment(ip=ip, task_comment_id=task_comment_id, comment=comment)

    @classmethod
    def delete_task_comment(cls, ip: str, task_comment_id: UUID,
                            group_id: UUID) -> Literal[True] | None:
        cls._ensure_task_comment_belongs_to_group(
            ip=ip, task_comment_id=task_comment_id, group_id=group_id)
        return DeleteTaskComment(ip=ip, task_comment_id=task_comment_id)

    @classmethod
    def get_task_comments(
        cls,
        ip: str,
        task_id: UUID,
        group_id: UUID,
        limit: int | None = 50,
    ) -> list[dict[str, str | None | datetime | dict[str, str | None]]] | None:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        effective_limit = min(limit or 50, 200)  # SECURITY FIX: VULN-010
        return GetTaskCommentsByTaskID(ip=ip, task_id=task_id, limit=effective_limit)

    @classmethod
    def get_task_history(
        cls,
        ip: str,
        task_id: UUID,
        group_id: UUID,
        limit: int | None = 50,
    ) -> list[dict[str, str | datetime | UUID | dict[str, str | None]]]:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        effective_limit = min(limit or 50, 200)  # SECURITY FIX: VULN-010
        return GetTaskHistoryByTaskID(ip=ip, task_id=task_id, limit=effective_limit)

    @staticmethod
    def _get_task_data(ip: str, task_id: UUID) -> dict[str, Any]:
        try:
            data = GetAllTaskParameter(ip=ip, task_id=task_id)
            with SessionLocal() as Session:
                db_task = Session.query(task_model.Task).filter(task_model.Task.id == task_id).first()
                if db_task:
                    data["_assignee_id"] = db_task.assignee_id
                    data["_reporter_id"] = db_task.reporter_id
            return data
        except Exception:
            return {}

    @staticmethod
    def __send_new_task_assigned_notification(
        ip: str, assignee_id: UUID | None, summary: str,
        group_id: UUID | None, reporter_id: UUID | None, priority: str | task_model.TaskPriority,
        task_id: UUID | None = None, actor_user_id: UUID | None = None,
    ) -> None:
        if assignee_id is None or not isinstance(group_id, UUID):
            return
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        reporter_name = ""
        if isinstance(reporter_id, UUID):
            reporter_name_obj = GetUserFullName(ip=ip, user_id=reporter_id)
            reporter_name = reporter_name_obj if isinstance(reporter_name_obj, str) else ""
        priority_str = priority.value if isinstance(priority, task_model.TaskPriority) else str(priority)
        try:
            notifier = NewTaskAssigned(
                receiver_user_id=assignee_id,
                task_summary=summary,
                group_name=group_name,
                reporter_name=reporter_name,
                task_priority=priority_str,
                task_due_at="",
            ).with_context(
                group_id=group_id, entity_type="task", entity_id=task_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            from core import logger
            logger.error(
                ip, {"error_type": type(e).__name__, "error_message": str(e)},
                "New task assigned notification send failed.")

    @staticmethod
    def __send_task_modify_notifications(
        ip: str, task_id: UUID, group_id: UUID, changes: list[str],
        old_task: dict[str, Any], new_status: task_model.TaskStatus | None,
        new_priority: task_model.TaskPriority | None,
        new_due_at: datetime | None, new_completed_at: datetime | None,
        actor_user_id: UUID | None,
    ) -> None:
        task_summary = old_task.get("summary", "") or old_task.get("issue_key", "")
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        changed_by = ""
        if isinstance(actor_user_id, UUID):
            changed_by_name = GetUserFullName(ip=ip, user_id=actor_user_id)
            changed_by = changed_by_name if isinstance(changed_by_name, str) else str(actor_user_id)
        receiver = old_task.get("_assignee_id") or old_task.get("_reporter_id") or actor_user_id
        if receiver is None:
            return
        context: dict[str, Any] = {
            "group_id": group_id, "entity_type": "task", "entity_id": task_id, "actor_user_id": actor_user_id}

        try:
            if "completed_at" in changes and new_completed_at is not None:
                notifier = TaskDone(
                    receiver_user_id=receiver,
                    task_summary=task_summary,
                    group_name=group_name,
                    completed_by=changed_by,
                )
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier.with_context(**context))())

            if "status" in changes and new_status is not None:
                old_val = old_task.get("status", "")
                new_val = new_status.value if hasattr(new_status, 'value') else str(new_status)
                notifier = TaskStatusChanged(
                    receiver_user_id=receiver,
                    task_summary=task_summary,
                    group_name=group_name,
                    old_status=str(old_val),
                    new_status=str(new_val),
                    changed_by=changed_by,
                )
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier.with_context(**context))())

            if "priority" in changes and new_priority is not None:
                old_val = old_task.get("priority", "")
                new_val = new_priority.value if hasattr(new_priority, 'value') else str(new_priority)
                notifier = TaskPriorityChanged(
                    receiver_user_id=receiver,
                    task_summary=task_summary,
                    group_name=group_name,
                    old_priority=str(old_val),
                    new_priority=str(new_val),
                    changed_by=changed_by,
                )
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier.with_context(**context))())

            if "due_at" in changes:
                old_val = old_task.get("due_at", "")
                old_str = old_val.isoformat() if isinstance(old_val, datetime) else str(old_val)
                new_str = new_due_at.isoformat() if isinstance(new_due_at, datetime) else str(new_due_at or "")
                notifier = TaskDueAtChanged(
                    receiver_user_id=receiver,
                    task_summary=task_summary,
                    group_name=group_name,
                    old_due_at=old_str,
                    new_due_at=new_str,
                    changed_by=changed_by,
                )
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier.with_context(**context))())
        except Exception as e:
            from core import logger
            logger.error(
                ip, {"error_type": type(e).__name__, "task_id": str(task_id), "error_message": str(e)},
                "Task modify notification send failed.")

    @staticmethod
    def __send_task_deleted_notification(
        ip: str, task_id: UUID, group_id: UUID,
        old_task: dict[str, Any], actor_user_id: UUID | None,
    ) -> None:
        task_summary = old_task.get("summary", "") or old_task.get("issue_key", "")
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        deleted_by = ""
        if isinstance(actor_user_id, UUID):
            deleted_by_name = GetUserFullName(ip=ip, user_id=actor_user_id)
            deleted_by = deleted_by_name if isinstance(deleted_by_name, str) else str(actor_user_id)
        receiver = old_task.get("_assignee_id") or old_task.get("_reporter_id")
        if receiver is None:
            return
        try:
            notifier = TaskDeleted(
                receiver_user_id=receiver,
                task_summary=task_summary,
                group_name=group_name,
                deleted_by=deleted_by,
            ).with_context(group_id=group_id, entity_type="task", entity_id=task_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            from core import logger
            logger.error(
                ip, {"error_type": type(e).__name__, "task_id": str(task_id), "error_message": str(e)},
                "Task deleted notification send failed.")

    @staticmethod
    def __send_task_new_comment_notification(
        ip: str, task_id: UUID, group_id: UUID,
        task_data: dict[str, Any], author_id: UUID | None, comment: str,
    ) -> None:
        task_summary = task_data.get("summary", "") or task_data.get("issue_key", "")
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        comment_author = ""
        if isinstance(author_id, UUID):
            author_name = GetUserFullName(ip=ip, user_id=author_id)
            comment_author = author_name if isinstance(author_name, str) else str(author_id)
        receiver = task_data.get("_assignee_id") or task_data.get("_reporter_id")
        if receiver is None:
            return
        try:
            notifier = TaskNewComment(
                receiver_user_id=receiver,
                task_summary=task_summary,
                group_name=group_name,
                comment_author=comment_author,
                comment_text=comment,
            ).with_context(group_id=group_id, entity_type="task", entity_id=task_id, actor_user_id=author_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            from core import logger
            logger.error(
                ip, {"error_type": type(e).__name__, "task_id": str(task_id), "error_message": str(e)},
                "Task new comment notification send failed.")
