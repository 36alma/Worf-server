"""MCP transport layer — SSE + Streamable HTTP with Bearer auth.

GET   /            → SSE connection
POST  /messages    → SSE message handler (from endpoint event)
POST  /            → Streamable HTTP (JSON-RPC 2.0)

Every request requires a valid Bearer token (``Authorization`` header or
``token`` query parameter). Returns 401 with OAuth resource-metadata link
for unauthenticated requests so the client can initiate the OAuth flow.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, cast

from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Scope, Receive, Send

from core import config, logger
from services.mcp.server import mcp_server

# --- Module-level state, populated by ``mcp_lifespan`` ---

_streamable_app: ASGIApp | None = None
_sse_transport: Any = None  # SseServerTransport – Any avoids private-import issues


@asynccontextmanager
async def mcp_lifespan() -> AsyncGenerator[None, None]:
    """Initialise Streamable HTTP + SSE transports.

    Must be nested inside the FastAPI app's ``lifespan`` in ``main.py``.
    """
    from mcp.server.fastmcp.server import StreamableHTTPASGIApp
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from mcp.server.sse import SseServerTransport
    from mcp.server.lowlevel.server import Server as MCPServer

    global _streamable_app, _sse_transport

    inner: MCPServer[object, object] = cast(
        MCPServer, getattr(mcp_server, "_mcp_server")
    )

    # --- Streamable HTTP ---
    manager = StreamableHTTPSessionManager(
        app=inner,
        json_response=False,
        stateless=True,
        security_settings=None,
    )
    _streamable_app = StreamableHTTPASGIApp(manager)
    logger.info(True, "MCP Streamable HTTP session manager started")

    # --- SSE ---
    _sse_transport = SseServerTransport("/messages")
    logger.info(True, "MCP SSE transport initialised")

    async with manager.run():
        try:
            yield
        finally:
            _streamable_app = None
            _sse_transport = None
            logger.info(True, "MCP transports stopped")


# --- Combined ASGI app (routes to correct transport) ---


class MCPTransport:
    """Routes an ASGI request to the correct transport handler.

    Handles three patterns:
    * ``GET /``        → SSE connection (long-lived).
    * ``POST /messages`` → SSE message (session_id in query).
    * ``POST /``      → Streamable HTTP (JSON-RPC body).
    """

    def _resolve_path(self, scope: Scope) -> str:
        path = scope.get("path", "") or "/"
        root_path = scope.get("root_path", "")
        # When a Starlette Route forwards to us the original path (e.g. "/mcp")
        # is preserved — strip the root_path so our routing patterns match.
        if root_path and path.startswith(root_path):
            path = path[len(root_path):] or "/"
        return path

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return

        method = scope.get("method", "GET")
        path = self._resolve_path(scope)

        if method == "GET" and path == "/":
            await self._handle_sse(scope, receive, send)
        elif method == "POST" and path.startswith("/messages"):
            await self._handle_sse_message(scope, receive, send)
        elif method == "POST":
            await self._handle_streamable(scope, receive, send)
        else:
            r = JSONResponse({"error": "Method not allowed"}, status_code=405)
            await r(scope, receive, send)

    # -- internal helpers ------------------------------------------------

    @staticmethod
    async def _handle_sse(scope: Scope, receive: Receive, send: Send):
        from mcp.server.models import InitializationOptions
        from mcp.types import ServerCapabilities, ToolsCapability

        transport = _sse_transport
        if transport is None:
            raise RuntimeError("SSE transport not initialised")

        opts = InitializationOptions(
            server_name="Worf API",
            server_version="1.0.0",
            capabilities=ServerCapabilities(
                tools=ToolsCapability(listChanged=False),
            ),
        )
        from mcp.server.lowlevel.server import Server as MCPServer
        inner: MCPServer[object, object] = cast(
            MCPServer, getattr(mcp_server, "_mcp_server")
        )
        ctx = transport.connect_sse(scope, receive, send)
        read_stream, write_stream = await ctx.__aenter__()
        try:
            await inner.run(read_stream, write_stream, opts)
        finally:
            await ctx.__aexit__(None, None, None)

    @staticmethod
    async def _handle_sse_message(scope: Scope, receive: Receive, send: Send):
        transport = _sse_transport
        if transport is None:
            r = JSONResponse({"error": "SSE transport not ready"}, status_code=503)
            await r(scope, receive, send)
            return
        await transport.handle_post_message(scope, receive, send)

    @staticmethod
    async def _handle_streamable(scope: Scope, receive: Receive, send: Send):
        handler = _streamable_app
        if handler is None:
            r = JSONResponse(
                {"error": "Streamable HTTP transport not ready"}, status_code=503
            )
            await r(scope, receive, send)
            return
        await handler(scope, receive, send)


# --- Bearer auth ASGI middleware ---


class BearerAuthASGIMiddleware:
    """Validates Bearer tokens for every MCP request.

    Reads token from:
    1. ``Authorization: Bearer <token>`` header, or
    2. ``token`` query parameter (SSE clients that cannot set headers).

    On success stores ``scope["user"]`` as an ``AuthenticatedUser``.
    On failure returns 401 with the OAuth resource-metadata link.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        token = self._extract_token(scope)
        if token is None:
            await self._unauthorized(scope, receive, send)
            return

        ip = self._client_ip(scope)

        try:
            from services.auth.token.access import AccessTokenCheck, AccessTokenUserID
            AccessTokenCheck(ip=ip, access_token=token)()
            user_id = AccessTokenUserID(ip=ip, access_token=token)
            scope["user"] = self._make_authenticated_user(str(user_id), ip)
        except Exception:
            await self._unauthorized(scope, receive, send)
            return

        await self.app(scope, receive, send)

    # -- helpers --------------------------------------------------------

    @staticmethod
    def _extract_token(scope: Scope) -> str | None:
        # 1. Authorization header
        headers = dict(scope.get("headers", []))
        raw = headers.get(b"authorization", b"").decode("utf-8", errors="replace")
        if raw.startswith("Bearer "):
            return raw[7:]

        # 2. query parameter (for SSE clients without custom-header support)
        qs = scope.get("query_string", b"").decode("utf-8", errors="replace")
        for part in qs.split("&"):
            if part.startswith("token="):
                return part[6:]
        return None

    @staticmethod
    def _make_authenticated_user(user_id: str, ip: str):
        from mcp.server.auth.provider import AccessToken
        from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
        return AuthenticatedUser(
            AccessToken(
                token=user_id, client_id=user_id, scopes=[], subject=user_id,
                claims={"ip": ip},
            )
        )

    @staticmethod
    def _client_ip(scope: Scope) -> str:
        client = scope.get("client")
        return client[0] if client else "0.0.0.0"

    @staticmethod
    async def _unauthorized(scope: Scope, receive: Receive, send: Send):
        r = JSONResponse(
            {"error": "unauthorized", "error_description": "Valid Bearer token required"},
            status_code=401,
            headers={
                "WWW-Authenticate": (
                    f'Bearer resource_metadata="{config.API_URL}'
                    '/.well-known/oauth-protected-resource"'
                ),
            },
        )
        await r(scope, receive, send)


# --- Public singleton (mounted in main.py) ---

mcp_asgi_app = BearerAuthASGIMiddleware(AuthContextMiddleware(MCPTransport()))
