from uuid import UUID
from typing import Any

from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit

from core import ValidationError
from schemas.IN import (
    CreateTask,
    CreateTaskCategory,
    CreateTaskComment,
    DeleteTask,
    DeleteTaskCategory,
    DeleteTaskComment,
    GetTask,
    GetTaskCategory,
    GetTaskComments,
    GetTaskHistory,
    GetTaskPanel,
    GetTaskPanelAll,
    ModifyTask,
    ModifyTaskCategory,
    ModifyTaskComment,
)
from services.auth.token.access import AccessTokenUserID
from services.group.utils.get.group_id import GroupID
from services.permissions import RequiredGroupPermissions
from services.task import TaskServices
from services.task.utils.get.cover import TaskIDCorver
from services.task.utils.get.history.conver import TaskHistoryCorver
from services.user.utils.get.user_id_corver import UserID
from utils import GetIP


app = APIRouter(
    prefix="/v1/task",
    tags=["Task"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Task_Api:
    def __init__(self) -> None:
        self.TASK = TaskServices()
        self.task_id_cover = TaskIDCorver()
        self.task_history_id_cover = TaskHistoryCorver()
        self._register_task_routes()
        self._register_category_routes()
        self._register_read_routes()
        self._register_comment_routes()


    @staticmethod
    def _to_uuid(ip: str, raw_value: str | None, field_name: str) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return UUID(raw_value)
        except (ValueError, TypeError):
            raise ValidationError(extra={}, ip=ip, message=f"A(z) {field_name} mező nem érvényes UUID.")

    def _to_task_uuid(self, ip: str, raw_value: str | None,
                      field_name: str = "task_id") -> UUID | None:
        if raw_value is None:
            return None
        try:
            return self.task_id_cover.decode(raw_value)
        except Exception:
            raise ValidationError(
                extra={}, ip=ip, message=f"A(z) {field_name} mező nem érvényes titkosított task azonosító.")

    def _encode_task_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        encoded = dict(payload)
        if isinstance(encoded.get("id"), UUID):
            encoded["id"] = self.task_id_cover.encode(encoded["id"])
        if isinstance(encoded.get("task_id"), UUID):
            encoded["task_id"] = self.task_id_cover.encode(encoded["task_id"])
        if isinstance(encoded.get("parent_task_id"), UUID):
            encoded["parent_task_id"] = self.task_id_cover.encode(encoded["parent_task_id"])
        return encoded

    def _encode_history_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        encoded = dict(payload)
        if isinstance(encoded.get("id"), UUID):
            encoded["id"] = self.task_history_id_cover.encode(encoded["id"])
        if isinstance(encoded.get("task_id"), UUID):
            encoded["task_id"] = self.task_id_cover.encode(encoded["task_id"])
        return encoded

    @staticmethod
    def _decode_optional_user_id(raw_value: str | None) -> UUID | None:
        if raw_value is None:
            return None
        if not raw_value.strip():
            return None
        return UserID().decode(raw_value)

    def _to_task_entity_uuid(self, ip: str, raw_value: str | None, field_name: str) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return self.task_id_cover.decode(raw_value)
        except Exception:
            raise ValidationError(
                extra={}, ip=ip, message=f"A(z) {field_name} mező nem érvényes titkosított azonosító.")

    @classmethod
    def _to_group_uuid(cls, ip: str, raw_value: str | None, field_name: str = "group_id") -> UUID:
        if raw_value is None:
            raise ValidationError(extra={}, ip=ip, message=f"A(z) {field_name} mező kötelező.")
        try:
            return GroupID().decode(raw_value)
        except Exception:
            parsed = cls._to_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
            if isinstance(parsed, UUID):
                return parsed
        raise ValidationError(
            extra={}, ip=ip, message=f"A(z) {field_name} mező nem érvényes csoport azonosító.")

    def _register_task_routes(self) -> None:
        @app.post("/create", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.task.create")
        def createtask(user: CreateTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            task_id = self.TASK.create_task(
                ip=ip,
                issue_key=user.issue_key,
                summary=user.summary,
                description=user.description,
                task_type=user.task_type,
                status=user.status,
                priority=user.priority,
                reporter_id=self._decode_optional_user_id(user.reporter_id),
                assignee_id=self._decode_optional_user_id(user.assignee_id),
                group_id=group_id,
                parent_task_id=self._to_task_uuid(ip, user.parent_task_id, "parent_task_id"),
                story_points=user.story_points,
                sprint_id=self._to_uuid(ip, user.sprint_id, "sprint_id"),
                actor_user_id=user_id,
            )
            return {"task_id": self.task_id_cover.encode(task_id)}

        @app.post("/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.task.modify")
        def modifytask(user: ModifyTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            task_id = self._to_task_uuid(ip, user.task_id, "task_id")
            assignee_id = self._decode_optional_user_id(user.assignee_id)
            reporter_id = self._decode_optional_user_id(user.reporter_id)

            if task_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_id mező kötelező.")

            changes = self.TASK.modify_task(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                summary=user.summary,
                description=user.description,
                task_type=user.task_type,
                status=user.status,
                priority=user.priority,
                assignee_id=assignee_id,
                reporter_id=reporter_id,
                story_points=user.story_points,
                due_at=user.due_at,
                started_at=user.started_at,
                completed_at=user.completed_at,
                is_archived=user.is_archived,
                sprint_id=self._to_uuid(ip, user.sprint_id, "sprint_id"),
                unassign_sprint=user.unassign_sprint,
                parent_task_id=self._to_task_uuid(ip, user.parent_task_id, "parent_task_id"),
                unassign_parent=user.unassign_parent,
                actor_user_id=user_id,
            )
            return {"task_id": self.task_id_cover.encode(task_id), "changes": changes}

        @app.post("/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.task.delete")
        def deletetask(user: DeleteTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            deleted: dict[str, bool | None] = {}
            for raw_task_id in user.task_id:
                task_id = self._to_task_uuid(ip=ip, raw_value=raw_task_id, field_name="task_id")
                if task_id is None:
                    raise ValidationError(extra={}, ip=ip, message="A task_id mező kötelező.")
                deleted[self.task_id_cover.encode(task_id)] = self.TASK.delete_task(
                    ip=ip, task_id=task_id, group_id=group_id)
            return {"deleted": deleted}

    def _register_read_routes(self) -> None:
        @app.post("/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.task.read")
        def gettask(user: GetTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_task_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_id mező kötelező.")
            task = self.TASK.get_task(ip=ip, task_id=task_id, group_id=group_id)
            return self._encode_task_payload(task)

        @app.post("/panel", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.task.read")
        # pyright: ignore[reportUnusedFunction]
        def gettaskpanel(user: GetTaskPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            panel = self.TASK.get_task_panel(
                ip=ip,
                user_id=user_id,
                group_id=group_id,
                page_number=user.page_number,
                load_task_number=user.load_task_number,
                scope=user.scope,
                sprint_id=self._to_uuid(ip, user.sprint_id, "sprint_id"),
                backlog_only=user.backlog_only,
                include_archived=user.include_archived,
            )
            panel["tasks"] = [self._encode_task_payload(task) for task in panel["tasks"]]
            return panel

        @app.post("/panel/all", dependencies=[Depends(rate_limit(120, 2))])
        def gettaskpanelall(user: GetTaskPanelAll, request: Request):  # pyright: ignore[reportUnusedFunction]
            # Nincs group_id, ezért nem a csoport-dekorátor véd: a token ellenőrzése után a LEKÉRDEZÉS
            # csak a `group.task.read` joggal rendelkező csoportok taskjait adja (a többi csendben kimarad).
            ip = GetIP(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.TASK.get_task_panel_all(
                ip=ip,
                user_id=user_id,
                page_number=user.page_number,
                load_number=user.load_number,
                scope=user.scope,
                include_archived=user.include_archived,
                exclude_done=user.exclude_done,
                overdue_only=user.overdue_only,
            )

        @app.post("/history/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.task.read")
        # pyright: ignore[reportUnusedFunction]
        def gettaskhistory(user: GetTaskHistory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_task_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_id mező kötelező.")
            history = self.TASK.get_task_history(
                ip=ip, task_id=task_id, group_id=group_id, limit=user.limit)
            return {"data": [self._encode_history_payload(row) for row in history]}

    def _register_category_routes(self) -> None:
        @app.post("/category/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.task.category.create")
        def createtaskcategory(user: CreateTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self.TASK.create_task_category(
                ip=ip,
                name=user.name,
                description=user.description,
                color=user.color,
                is_global=user.is_global,
                group_id=group_id,
                created_by=self._to_uuid(ip, user.created_by, "created_by"),
            )
            return {"task_category_id": self.task_id_cover.encode(task_category_id)}

        @app.post("/category/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.task.category.modify")
        # pyright: ignore[reportUnusedFunction]
        def modifytaskcategory(user: ModifyTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self._to_task_entity_uuid(
                ip, user.task_category_id, "task_category_id")
            if task_category_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_category_id mező kötelező.")

            changes = self.TASK.modify_task_category(
                ip=ip,
                task_category_id=task_category_id,
                group_id=group_id,
                name=user.name,
                description=user.description,
                color=user.color,
                is_global=user.is_global,
                task_group_id=self._to_uuid(ip, user.task_group_id, "task_group_id"),
            )
            return {"task_category_id": self.task_id_cover.encode(
                task_category_id), "changes": changes}

        @app.post("/category/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.task.category.delete")
        # pyright: ignore[reportUnusedFunction]
        def deletetaskcategory(user: DeleteTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self._to_task_entity_uuid(
                ip, user.task_category_id, "task_category_id")
            if task_category_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_category_id mező kötelező.")
            return {"deleted": self.TASK.delete_task_category(
                ip=ip, task_category_id=task_category_id, group_id=group_id)}

        @app.post("/category/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.task.category.read")
        # pyright: ignore[reportUnusedFunction]
        def gettaskcategory(user: GetTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self._to_task_entity_uuid(
                ip, user.task_category_id, "task_category_id")
            task_categories = self.TASK.get_task_category(
                ip=ip,
                task_category_id=task_category_id,
                group_id=group_id,
                is_global=user.is_global,
                limit=user.limit,
            )
            encoded_task_categories: list[dict[str, Any]] = []
            for category in task_categories:
                encoded_category = dict(category)
                id_val = encoded_category.get("id")
                if isinstance(id_val, UUID):
                    encoded_category["id"] = self.task_id_cover.encode(id_val)
                encoded_task_categories.append(encoded_category)
            return {
                "task_categories": encoded_task_categories
            }

    def _register_comment_routes(self) -> None:
        @app.post("/comment/create", dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions("group.task.comment.create")
        # pyright: ignore[reportUnusedFunction]
        def createtaskcomment(user: CreateTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_task_uuid(ip, user.task_id, "task_id")
            author_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            if task_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_id mező kötelező.")
            task_comment_id = self.TASK.create_task_comment(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                author_id=author_id,
                comment=user.comment,
            )
            return {"task_comment_id": self.task_id_cover.encode(task_comment_id)}

        @app.post("/comment/modify", dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions("group.task.comment.modify")
        # pyright: ignore[reportUnusedFunction]
        def modifytaskcomment(user: ModifyTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_comment_id = self._to_task_entity_uuid(ip, user.task_comment_id, "task_comment_id")
            if task_comment_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_comment_id mező kötelező.")
            changes = self.TASK.modify_task_comment(
                ip=ip,
                task_comment_id=task_comment_id,
                group_id=group_id,
                comment=user.comment)
            return {"task_comment_id": self.task_id_cover.encode(
                task_comment_id), "changes": changes}

        @app.post("/comment/delete", dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions("group.task.comment.delete")
        # pyright: ignore[reportUnusedFunction]
        def deletetaskcomment(user: DeleteTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_comment_id = self._to_task_entity_uuid(ip, user.task_comment_id, "task_comment_id")
            if task_comment_id is None:
                raise ValidationError(extra={}, ip=ip, message="A task_comment_id mező kötelező.")
            return {"deleted": self.TASK.delete_task_comment(
                ip=ip, task_comment_id=task_comment_id, group_id=group_id)}

        @app.post("/comment/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.task.comment.read")
        # pyright: ignore[reportUnusedFunction]
        def gettaskcomments(user: GetTaskComments, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_task_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(ip=ip, message="A task_id mező kötelező.", extra={})
            comments = self.TASK.get_task_comments(
                ip=ip, task_id=task_id, group_id=group_id, limit=user.limit)
            return {"task_comments": comments}


Task_Api()
