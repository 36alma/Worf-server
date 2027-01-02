"""ASGI middleware: a tiltott IP kérése a kérés elején elutasításra kerül."""
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from core import config, logger
from services.security import ip_ban
from utils.ip import get_client_ip

# A bejelentkezéshez vezető útvonalak: az automatikus tiltás csak ezeket zárja, és hiba esetén is zárva maradnak.
LOGIN_PATHS = (
    "/v1/auth/login", "/v1/auth/register", "/v1/auth/forget-password", "/v1/auth/reset-password",
    "/v1/auth/multi-factor-authentication", "/oauth/authorize", "/oauth/security", "/oauth/register", "/v1/oauth/authorize")


def _is_login(path: str) -> bool:
    return path.startswith(LOGIN_PATHS)


class IpBanMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        try:
            banned = await run_in_threadpool(ip_ban.ban_scope, get_client_ip(Request(scope)))
        except Exception as exc:  # noqa: BLE001 - se Redis, se adatbázis: a belépés nem folytatódhat
            logger.error(False, {"event": "BanLookupFailed", "error_type": type(exc).__name__},
                         "Az IP-tiltás nem ellenőrizhető.")
            if _is_login(path):
                await JSONResponse({"detail": "A szolgáltatás átmenetileg nem elérhető."}, 503)(scope, receive, send)
                return
            banned = ""
        if banned == ip_ban.SCOPE_ALL or (banned == ip_ban.SCOPE_LOGIN and _is_login(path)):
            message = f"Erről a címről a hozzáférés átmenetileg tiltva van. Felülvizsgálat: {config.SUPPORT_MAIL}"
            await JSONResponse({"detail": message}, 403)(scope, receive, send)
            return
        await self.app(scope, receive, send)
