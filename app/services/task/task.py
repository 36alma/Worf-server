from typing import Any, Literal, Optional, cast
from uuid import UUID
import math
from enum import Enum

from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, ValidationError
from db.session import SessionLocal
from models import task_category, task_comment_model, task_model
from services.task.utils.create.category import CreateTaskCategory
from services.task.utils.create.comment import CreateTaskComment
from services.task.utils.create.task import CreateTask
from services.task.utils.delete.category import DeleteTaskCategory
from services.task.utils.delete.comment import DeleteTaskComment
from services.task.utils.delete.task import DeleteTask
from services.task.utils.get.all import GetAllTaskParameter
from services.task.utils.get.category.all_parameter import GetTaskCategory
from services.task.utils.get.comment.all_from_task_id import GetTaskCommentsByTaskID
from services.task.utils.get.history.all_from_task_id import GetTaskHistoryByTaskID
from services.task.utils.modify.category import ModifyTaskCategory
from services.task.utils.modify.comment import ModifyTaskComment
from services.task.utils.modify.task import ModifyTask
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
            message=f"Érvénytelen {field_name} érték: '{raw_value}'. Megengedett értékek: {allowed_values}.",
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
                            message=f"(TASK_ID:{task_id} GROUP_ID:{group_id}) A task nem található ebben a csoportban.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=f"(TASK_ID:{task_id} GROUP_ID:{group_id}) Hiba a task-csoport kapcsolat ellenőrzésekor: {exc}",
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
                            message=(
                                f"(TASK_COMMENT_ID:{task_comment_id} GROUP_ID:{group_id}) "
                                "A komment nem található ebben a csoportban."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(TASK_COMMENT_ID:{task_comment_id} GROUP_ID:{group_id}) "
                        f"Hiba a komment-csoport kapcsolat ellenőrzésekor: {exc}"
                    ),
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
        actor_user_id: UUID | None = None,
    ) -> UUID:
        return CreateTask(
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
            actor_user_id=actor_user_id,
        )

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
        actor_user_id: UUID | None = None,
    ) -> list[str] | None:
        _task_type = cls._to_task_type(
            ip=ip, task_type=task_type) if task_type is not None else None
        _status = cls._to_task_status(ip=ip, status=status) if status is not None else None
        _priority = cls._to_task_priority(
            ip=ip, priority=priority) if priority is not None else None
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        return ModifyTask(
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
            actor_user_id=actor_user_id,
        )

    @classmethod
    def delete_task(cls, ip: str, task_id: UUID, group_id: UUID) -> Literal[True] | None:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        return DeleteTask(ip=ip, task_id=task_id)

    @classmethod
    def get_task(cls, ip: str, task_id: UUID, group_id: UUID) -> dict[str, Any]:
        cls._ensure_task_belongs_to_group(ip=ip, task_id=task_id, group_id=group_id)
        return GetAllTaskParameter(ip=ip, task_id=task_id)

    @classmethod
    def get_task_panel(
        cls,
        ip: str,
        user_id: UUID,
        group_id: UUID,
        page_number: int,
        load_task_number: int,
        scope: Literal["all", "assigned_to_me", "reported_by_me"] = "all",
    ) -> dict[str, Any]:
        if page_number <= 0:
            raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.")
        if load_task_number <= 0:
            raise ValidationError(ip=ip, message="A betöltési méret legalább 1 kell legyen.")
        if load_task_number > 100:
            raise ValidationError(ip=ip, message="Egy oldalon legfeljebb 100 task kérhető.")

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

        offset = (page_number - 1) * load_task_number
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    total_tasks = Session.query(task_model.Task).where(filters).count()
                    if total_tasks == 0:
                        raise RecordNotFoundError(
                            ip=ip, message="Nincs elérhető task ehhez a lekérdezéshez.")

                    total_pages = math.ceil(total_tasks / load_task_number)
                    if page_number > total_pages:
                        raise RecordNotFoundError(ip=ip, message="A megadott oldalon nincs task.")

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
                raise DatabaseError(ip=ip, message=f"Hiba a task panel lekérdezése közben: {exc}")

        return {
            "tasks": [GetAllTaskParameter(ip=ip, task_id=task_id) for task_id in task_ids],
            "total_tasks": total_tasks,
            "total_pages": total_pages,
            "current_page": page_number,
        }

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
            raise ValidationError(ip=ip, message="Task kategóriához kötelező az érvényes group_id.")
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
        return ModifyTaskCategory(
            ip=ip,
            task_category_id=task_category_id,
            name=name,
            description=description,
            color=color,
            is_global=False if isinstance(is_global, bool) else is_global,
            group_id=task_group_id if isinstance(task_group_id, UUID) else group_id,
        )

    @classmethod
    def delete_task_category(cls, ip: str, task_category_id: UUID,
                             group_id: UUID) -> Literal[True] | None:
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
                            message=(
                                f"(TASK_CATEGORY_ID:{task_category_id} GROUP_ID:{group_id}) "
                                "A task kategória nem található ebben a csoportban."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(TASK_CATEGORY_ID:{task_category_id} GROUP_ID:{group_id}) "
                        f"Hiba a kategória-csoport kapcsolat ellenőrzésekor: {exc}"
                    ),
                )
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
        return CreateTaskComment(ip=ip, task_id=task_id, author_id=author_id, comment=comment)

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
