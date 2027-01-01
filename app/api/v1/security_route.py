from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from schemas.IN.security import BanIP, BanList, LockAccount, LockList, UnbanIP, UnlockAccount
from services.auth.token.access import AccessTokenUserID
from services.permissions import RequiredPermissions
from services.security import admin
from services.user.utils.get.user_id_corver import UserID
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/security", tags=["Security"], dependencies=[Depends(rate_limit(30, 5))])


def _actor(ip: str, bearer: str) -> UUID:
    return AccessTokenUserID(ip=ip, access_token=bearer)  # type: ignore[return-value]


class Security_API:
    def __init__(self) -> None:
        self._register_account_routes()
        self._register_ip_routes()

    def _register_account_routes(self) -> None:
        @app.post("/account/lock")
        @RequiredPermissions("security.account.manage")
        def lock_account(user: LockAccount, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            admin.lock_account(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id), user.reason,
                               user.hours, user.totp)
            return {"message": "A fiók zárolva."}

        @app.post("/account/unlock")
        @RequiredPermissions("security.account.manage")
        def unlock_account(user: UnlockAccount, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            admin.unlock_account(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id), user.totp)
            return {"message": "A zárolás feloldva."}

        @app.post("/account/locks")
        @RequiredPermissions("security.account.manage")
        def list_locks(user: LockList, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            return {"locks": admin.list_locks(user.limit, user.offset)}

    def _register_ip_routes(self) -> None:
        @app.post("/ip/ban")
        @RequiredPermissions("security.ip.manage")
        def ban_ip(user: BanIP, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            ban_id = admin.ban_ip(ip, _actor(ip, user.Bearer), user.ip, user.reason, user.days, user.totp)
            return {"message": "Az IP-cím tiltva.", "ban_id": ban_id}

        @app.post("/ip/unban")
        @RequiredPermissions("security.ip.manage")
        def unban_ip(user: UnbanIP, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            count = admin.unban_ip(ip, _actor(ip, user.Bearer), user.ban_id, user.ip, user.totp)
            return {"message": "A tiltás feloldva.", "count": count}

        @app.post("/ip/bans")
        @RequiredPermissions("security.ip.manage")
        def list_bans(user: BanList, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            return {"bans": admin.list_bans(user.limit, user.offset)}


Security_API()
