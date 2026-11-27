from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from core import AuthenticationError, ValidationError
from schemas.IN.poll import (
    ActivatePoll,
    AddPollOption,
    ClosePoll,
    CreatePoll,
    DeletePoll,
    DeletePollOption,
    GetPoll,
    ListPolls,
    ModifyPoll,
    ModifyPollOption,
    ReorderPollOptions,
)
from services.auth.token.access import AccessTokenUserID
from services.group.utils.get.group_id import GroupID
from services.permissions import RequiredGroupPermissions
from services.poll import PollServices
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/poll",
    tags=["Poll"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Poll_Api:
    def __init__(self) -> None:
        self.POLL = PollServices()
        self._register_poll_routes()
        self._register_option_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    @staticmethod
    def _to_uuid(ip: str, raw_value: str, field_name: str) -> UUID:
        try:
            return UUID(raw_value)
        except (ValueError, TypeError):
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes UUID.")

    @classmethod
    def _to_group_uuid(cls, ip: str, raw_value: str) -> UUID:
        try:
            return GroupID().decode(raw_value)
        except Exception:
            return cls._to_uuid(ip, raw_value, "group_id")

    @staticmethod
    def _jsonable(payload: dict[str, Any]) -> dict[str, Any]:
        """Az UUID-k stringként mennek ki (az opciók közt is)."""
        def conv(value: Any) -> Any:
            if isinstance(value, UUID):
                return str(value)
            if isinstance(value, dict):
                return {k: conv(v) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
            if isinstance(value, list):
                return [conv(v) for v in value]  # pyright: ignore[reportUnknownVariableType]
            return value
        return conv(payload)

    def _register_poll_routes(self) -> None:
        @app.post("/create", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.create")
        def createpoll(user: CreatePoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            poll_id = self.POLL.create_poll(
                ip, group_id=group_id, created_by=user_id, question=user.question, options=user.options,
                allow_multiple=user.allow_multiple, max_choices=user.max_choices,
                is_anonymous=user.is_anonymous, show_results_before_close=user.show_results_before_close)
            return {"poll_id": str(poll_id)}

        @app.post("/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.poll.read")
        def getpoll(user: GetPoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self._jsonable(self.POLL.get_poll(
                ip, self._to_uuid(ip, user.poll_id, "poll_id"), group_id, viewer_id=user_id))

        @app.post("/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.poll.read")
        def listpolls(user: ListPolls, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip, user.group_id)
            polls = self.POLL.list_polls(ip, group_id, user.status, user.limit, user.offset)
            return {"data": [self._jsonable(p) for p in polls]}

        @app.post("/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def modifypoll(user: ModifyPoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._to_group_uuid(ip, user.group_id)
            poll_id = self._to_uuid(ip, user.poll_id, "poll_id")
            changes = self.POLL.modify_poll(
                ip, poll_id, group_id, question=user.question, allow_multiple=user.allow_multiple,
                max_choices=user.max_choices, clear_max_choices=user.clear_max_choices,
                is_anonymous=user.is_anonymous, show_results_before_close=user.show_results_before_close)
            return {"poll_id": str(poll_id), "changes": changes}

        @app.post("/activate", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def activatepoll(user: ActivatePoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            self.POLL.activate_poll(ip, self._to_uuid(ip, user.poll_id, "poll_id"),
                                    self._to_group_uuid(ip, user.group_id), actor_id)
            return {"status": "ACTIVE"}

        @app.post("/close", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def closepoll(user: ClosePoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            self.POLL.close_poll(ip, self._to_uuid(ip, user.poll_id, "poll_id"),
                                 self._to_group_uuid(ip, user.group_id), actor_id)
            return {"status": "CLOSED"}

        @app.post("/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.poll.delete")
        def deletepoll(user: DeletePoll, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {"deleted": self.POLL.delete_poll(ip, self._to_uuid(ip, user.poll_id, "poll_id"),
                                                     self._to_group_uuid(ip, user.group_id))}

    def _register_option_routes(self) -> None:
        @app.post("/option/add", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def addpolloption(user: AddPollOption, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            option_id = self.POLL.add_option(ip, self._to_uuid(ip, user.poll_id, "poll_id"),
                                             self._to_group_uuid(ip, user.group_id), user.text)
            return {"option_id": str(option_id)}

        @app.post("/option/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def modifypolloption(user: ModifyPollOption, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            changed = self.POLL.modify_option(
                ip, self._to_uuid(ip, user.poll_id, "poll_id"), self._to_group_uuid(ip, user.group_id),
                self._to_uuid(ip, user.option_id, "option_id"), user.text)
            return {"changed": changed}

        @app.post("/option/reorder", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def reorderpolloptions(user: ReorderPollOptions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            self.POLL.reorder_options(
                ip, self._to_uuid(ip, user.poll_id, "poll_id"), self._to_group_uuid(ip, user.group_id),
                [self._to_uuid(ip, o, "option_ids") for o in user.option_ids])
            return {"reordered": True}

        @app.post("/option/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def deletepolloption(user: DeletePollOption, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {"deleted": self.POLL.delete_option(
                ip, self._to_uuid(ip, user.poll_id, "poll_id"), self._to_group_uuid(ip, user.group_id),
                self._to_uuid(ip, user.option_id, "option_id"))}


Poll_Api()
