from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi_limiter.depends import RateLimiter

from core import AuthenticationError, ValidationError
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
    GetTaskPanel,
    ModifyTask,
    ModifyTaskCategory,
    ModifyTaskComment,
)
from services.auth.token.access import AccessTokenUserID
from services.group.utils.get.group_id import GroupID
from services.permissions import RequiredGroupPermissions
from services.task import TaskServices


app = APIRouter(
    prefix="/v1/task",
    tags=["Task"],
    dependencies=[Depends(RateLimiter(times=200, minutes=5))],
)


class Task_Api:
    def __init__(self) -> None:
        self.TASK = TaskServices()
        self._register_router()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = request.headers.get("x-forwarded-for")
        if isinstance(ip, str) and ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    @staticmethod
    def _to_uuid(ip: str, raw_value: str | None, field_name: str) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return UUID(raw_value)
        except (ValueError, TypeError):
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes UUID.")

    @classmethod
    def _to_group_uuid(cls, ip: str, raw_value: str | None, field_name: str = "group_id") -> UUID:
        if raw_value is None:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező kötelező.")
        try:
            return GroupID().decode(raw_value)
        except Exception:
            parsed = cls._to_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
            if isinstance(parsed, UUID):
                return parsed
        raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes csoport azonosító.")

    def _register_router(self) -> None:
        @app.post("/create", dependencies=[Depends(RateLimiter(times=60, minutes=5))])
        @RequiredGroupPermissions("group.task.create")
        def createtask(user: CreateTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self.TASK.create_task(
                ip=ip,
                issue_key=user.issue_key,
                summary=user.summary,
                description=user.description,
                task_type=user.task_type,
                status=user.status,
                priority=user.priority,
                reporter_id=self._to_uuid(ip, user.reporter_id, "reporter_id"),
                assignee_id=self._to_uuid(ip, user.assignee_id, "assignee_id"),
                group_id=group_id,
                parent_task_id=self._to_uuid(ip, user.parent_task_id, "parent_task_id"),
                story_points=user.story_points,
            )
            return {"task_id": str(task_id)}

        @app.post("/modify", dependencies=[Depends(RateLimiter(times=60, minutes=5))])
        @RequiredGroupPermissions("group.task.modify")
        def modifytask(user: ModifyTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(ip=ip, message="A task_id mező kötelező.")

            changes = self.TASK.modify_task(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                summary=user.summary,
                description=user.description,
                task_type=user.task_type,
                status=user.status,
                priority=user.priority,
                assignee_id=self._to_uuid(ip, user.assignee_id, "assignee_id"),
                reporter_id=self._to_uuid(ip, user.reporter_id, "reporter_id"),
                task_group_id=self._to_uuid(ip, user.task_group_id, "task_group_id"),
                story_points=user.story_points,
                due_at=user.due_at,
                started_at=user.started_at,
                completed_at=user.completed_at,
                is_archived=user.is_archived,
            )
            return {"task_id": str(task_id), "changes": changes}

        @app.post("/delete", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
        @RequiredGroupPermissions("group.task.delete")
        def deletetask(user: DeleteTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            deleted: dict[str, bool | None] = {}
            for task_id in user.task_id:
                deleted[str(task_id)] = self.TASK.delete_task(ip=ip, task_id=task_id, group_id=group_id)
            return {"deleted": deleted}

        @app.post("/get", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredGroupPermissions("group.task.read")
        def gettask(user: GetTask, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(ip=ip, message="A task_id mező kötelező.")
            return self.TASK.get_task(ip=ip, task_id=task_id, group_id=group_id)

        @app.post("/panel", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredGroupPermissions("group.task.read")
        def gettaskpanel(user: GetTaskPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.TASK.get_task_panel(
                ip=ip,
                user_id=user_id,
                group_id=group_id,
                page_number=user.page_number,
                load_task_number=user.load_task_number,
                scope=user.scope,  # type: ignore[arg-type]
            )

        @app.post("/category/create", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
        @RequiredGroupPermissions("group.task.category.create")
        def createtaskcategory(user: CreateTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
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
            return {"task_category_id": str(task_category_id)}

        @app.post("/category/modify", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
        @RequiredGroupPermissions("group.task.category.modify")
        def modifytaskcategory(user: ModifyTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self._to_uuid(ip, user.task_category_id, "task_category_id")
            if task_category_id is None:
                raise ValidationError(ip=ip, message="A task_category_id mező kötelező.")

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
            return {"task_category_id": str(task_category_id), "changes": changes}

        @app.post("/category/delete", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
        @RequiredGroupPermissions("group.task.category.delete")
        def deletetaskcategory(user: DeleteTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_category_id = self._to_uuid(ip, user.task_category_id, "task_category_id")
            if task_category_id is None:
                raise ValidationError(ip=ip, message="A task_category_id mező kötelező.")
            return {"deleted": self.TASK.delete_task_category(ip=ip, task_category_id=task_category_id, group_id=group_id)}

        @app.post("/category/get", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredGroupPermissions("group.task.category.read")
        def gettaskcategory(user: GetTaskCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            return {
                "task_categories": self.TASK.get_task_category(
                    ip=ip,
                    task_category_id=self._to_uuid(ip, user.task_category_id, "task_category_id"),
                    group_id=group_id,
                    is_global=user.is_global,
                    limit=user.limit,
                )
            }

        @app.post("/comment/create", dependencies=[Depends(RateLimiter(times=90, minutes=2))])
        @RequiredGroupPermissions("group.task.comment.create")
        def createtaskcomment(user: CreateTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(ip=ip, message="A task_id mező kötelező.")

            task_comment_id = self.TASK.create_task_comment(
                ip=ip,
                task_id=task_id,
                group_id=group_id,
                author_id=self._to_uuid(ip, user.author_id, "author_id"),
                comment=user.comment,
            )
            return {"task_comment_id": str(task_comment_id)}

        @app.post("/comment/modify", dependencies=[Depends(RateLimiter(times=90, minutes=2))])
        @RequiredGroupPermissions("group.task.comment.modify")
        def modifytaskcomment(user: ModifyTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_comment_id = self._to_uuid(ip, user.task_comment_id, "task_comment_id")
            if task_comment_id is None:
                raise ValidationError(ip=ip, message="A task_comment_id mező kötelező.")
            changes = self.TASK.modify_task_comment(ip=ip, task_comment_id=task_comment_id, group_id=group_id, comment=user.comment)
            return {"task_comment_id": str(task_comment_id), "changes": changes}

        @app.post("/comment/delete", dependencies=[Depends(RateLimiter(times=90, minutes=2))])
        @RequiredGroupPermissions("group.task.comment.delete")
        def deletetaskcomment(user: DeleteTaskComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_comment_id = self._to_uuid(ip, user.task_comment_id, "task_comment_id")
            if task_comment_id is None:
                raise ValidationError(ip=ip, message="A task_comment_id mező kötelező.")
            return {"deleted": self.TASK.delete_task_comment(ip=ip, task_comment_id=task_comment_id, group_id=group_id)}

        @app.post("/comment/get", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredGroupPermissions("group.task.comment.read")
        def gettaskcomments(user: GetTaskComments, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            task_id = self._to_uuid(ip, user.task_id, "task_id")
            if task_id is None:
                raise ValidationError(ip=ip, message="A task_id mező kötelező.")
            return {"task_comments": self.TASK.get_task_comments(ip=ip, task_id=task_id, group_id=group_id, limit=user.limit)}


Task_Api()
