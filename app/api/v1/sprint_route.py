from uuid import UUID

from fastapi import APIRouter, Depends, Request

from core import AuthenticationError, ValidationError, logger
from schemas.IN import SprintBase, SprintCreate, SprintList, SprintModify
from services.auth.token.access import AccessTokenUserID
from services.group.utils.get.group_id import GroupID
from services.permissions import RequiredGroupPermissions
from services.task.sprint import Sprint
from services.task.utils.get.cover import TaskIDCorver
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/sprint",
    tags=["Sprint"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Sprint_API():
    def __init__(self) -> None:
        self.SPRINT = Sprint()
        self.task_id_cover = TaskIDCorver()
        self._register_sprint_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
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
        raise ValidationError(
            ip=ip, message=f"A(z) {field_name} mező nem érvényes csoport azonosító.")

    def _to_sprint_uuid(self, ip: str, raw_value: str | None, field_name: str = "sprint_id") -> UUID:
        sprint_id = self._to_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
        if sprint_id is None:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező kötelező.")
        return sprint_id

    def _register_sprint_routes(self) -> None:
        @app.post("/create", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.sprint.create")
        def createsprint(user: SprintCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self.SPRINT.CreateSprint(
                ip=ip,
                group_id=group_id,
                sprint_name=user.sprint_name,
                start_date=user.start_date,
                end_date=user.end_date,
                sprint_goal=user.sprint_goal,
            )
            logger.info(ip=ip, e=f"(GROUP_ID:{group_id}) Sprint létrehozási kérés sikeres.")
            return {"sprint_id": str(sprint_id)}

        @app.post("/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.sprint.modify")
        def modifysprint(user: SprintModify, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self._to_sprint_uuid(ip=ip, raw_value=user.sprint_id)
            changes = self.SPRINT.ModifySprint(
                ip=ip,
                sprint_id=sprint_id,
                group_id=group_id,
                sprint_name=user.sprint_name,
                sprint_goal=user.sprint_goal,
                start_date=user.start_date,
                end_date=user.end_date,
            )
            return {"sprint_id": str(sprint_id), "changes": changes}

        @app.post("/start", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.sprint.start")
        def startsprint(user: SprintBase, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self._to_sprint_uuid(ip=ip, raw_value=user.sprint_id)
            sprint = self.SPRINT.StartSprint(ip=ip, sprint_id=sprint_id, group_id=group_id)
            logger.info(ip=ip, e=f"(SPRINT_ID:{sprint_id}) Sprint indítási kérés sikeres.")
            return {"sprint_id": str(sprint_id), "status": sprint.status}

        @app.post("/close", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.sprint.close")
        def closesprint(user: SprintBase, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self._to_sprint_uuid(ip=ip, raw_value=user.sprint_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            result = self.SPRINT.CloseSprint(
                ip=ip, sprint_id=sprint_id, group_id=group_id, actor_user_id=user_id)
            logger.info(ip=ip, e=f"(SPRINT_ID:{sprint_id}) Sprint lezárási kérés sikeres.")
            return {
                "sprint_id": str(sprint_id),
                "status": result["sprint"].status,
                "unassigned_task_ids": [
                    self.task_id_cover.encode(task_id)
                    for task_id in result["unassigned_task_ids"]
                ],
                "archived_task_ids": [
                    self.task_id_cover.encode(task_id)
                    for task_id in result["archived_task_ids"]
                ],
            }

        @app.post("/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.sprint.delete")
        def deletesprint(user: SprintBase, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self._to_sprint_uuid(ip=ip, raw_value=user.sprint_id)
            deleted = self.SPRINT.DeleteSprint(ip=ip, sprint_id=sprint_id, group_id=group_id)
            return {"sprint_id": str(sprint_id), "deleted": bool(deleted)}

        @app.post("/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.sprint.read")
        def getsprint(user: SprintBase, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprint_id = self._to_sprint_uuid(ip=ip, raw_value=user.sprint_id)
            sprint = self.SPRINT.GetSprint(ip=ip, sprint_id=sprint_id, group_id=group_id)
            return {"sprint": sprint}

        @app.post("/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.sprint.read")
        def listsprints(user: SprintList, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            sprints = self.SPRINT.ListSprints(ip=ip, group_id=group_id, limit=user.limit)
            return {"sprints": sprints}


Sprint_API()
