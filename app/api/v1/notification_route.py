from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from core import AuthenticationError
from schemas.IN import (
    InboxAction,
    InboxArchive,
    InboxCount,
    InboxDelete,
    InboxList,
    InboxMarkRead,
    NotificationPreferencesGet,
    NotificationPreferencesReset,
    NotificationPreferencesSet,
)
from services.auth.token.access import AccessTokenUserID
from services.notifiers.inbox.action import ExecuteInboxAction
from services.notifiers.inbox.mark import ArchiveInboxItems, DeleteInboxItems, MarkInboxRead
from services.notifiers.inbox.read import CountUnreadInboxItems, ListInboxItems
from services.notifiers.preferences import (
    GetNotificationPreferences,
    ResetNotificationPreferences,
    SetNotificationPreferences,
)
from services.permissions import RequiredPermissions
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/notification",
    tags=["Notification"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Notification_API:
    """A felhasználó SAJÁT értesítései (inbox) és értesítési beállításai (kivételek).

    Egyik végpont sem kap más felhasználóra mutató azonosítót: a hívót mindig a Bearer token azonosítja, és minden
    lekérdezés az ő soraira szűr. A globális `notification.*` jog (minden alapszerepkörnek megvan) OAuth/MCP
    tokeneknél scope-ként is érvényesül; az inbox-akciók ezen felül a domain saját jogát is ellenőrzik."""

    def __init__(self) -> None:
        self._register_preference_routes()
        self._register_inbox_routes()
        self._register_inbox_modify_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    @staticmethod
    def _user_id(ip: str, bearer: str) -> UUID:
        return AccessTokenUserID(ip=ip, access_token=bearer)

    def _register_preference_routes(self) -> None:
        @app.post("/preferences/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("notification.read")
        def notificationpreferencesget(user: NotificationPreferencesGet, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return GetNotificationPreferences(ip=ip, user_id=self._user_id(ip, user.Bearer))

        @app.post("/preferences/set", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def notificationpreferencesset(user: NotificationPreferencesSet, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return SetNotificationPreferences(ip=ip, user_id=self._user_id(ip, user.Bearer), changes=user.changes)

        @app.post("/preferences/reset", dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions("notification.modify")
        def notificationpreferencesreset(user: NotificationPreferencesReset, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return ResetNotificationPreferences(ip=ip, user_id=self._user_id(ip, user.Bearer), group_id=user.group_id)

    def _register_inbox_routes(self) -> None:
        @app.post("/inbox/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("notification.read")
        def inboxlist(user: InboxList, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return ListInboxItems(
                ip=ip, user_id=self._user_id(ip, user.Bearer), filter_name=user.filter,
                category=user.category, before=user.before, load_number=user.load_number)

        @app.post("/inbox/count", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("notification.read")
        def inboxcount(user: InboxCount, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return CountUnreadInboxItems(ip=ip, user_id=self._user_id(ip, user.Bearer))

        @app.post("/inbox/action", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredPermissions("notification.action")
        def inboxaction(user: InboxAction, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return ExecuteInboxAction(
                ip=ip, user_id=self._user_id(ip, user.Bearer),
                notification_id=user.notification_id, action=user.action)

    def _register_inbox_modify_routes(self) -> None:
        @app.post("/inbox/read", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def inboxread(user: InboxMarkRead, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return MarkInboxRead(
                ip=ip, user_id=self._user_id(ip, user.Bearer), notification_ids=user.notification_ids,
                all_items=user.all, read=user.read)

        @app.post("/inbox/archive", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def inboxarchive(user: InboxArchive, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return ArchiveInboxItems(
                ip=ip, user_id=self._user_id(ip, user.Bearer), notification_ids=user.notification_ids,
                archived=user.archived)

        @app.post("/inbox/delete", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def inboxdelete(user: InboxDelete, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return DeleteInboxItems(ip=ip, user_id=self._user_id(ip, user.Bearer), notification_ids=user.notification_ids)


Notification_API()
