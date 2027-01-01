"""ASGI middleware: minden HTTP kéréshez audit kontextust nyit."""
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from services.audit import context
from utils.ip import get_client_ip


class AuditContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            ip: str | None = get_client_ip(Request(scope))
        except Exception:  # noqa: BLE001 - IP nélkül is kiszolgálható a kérés, a hitelesítés dönt róla
            ip = None
        token = context.begin(ip, scope.get("path", ""))
        try:
            await self.app(scope, receive, send)
        finally:
            context.end(token)
