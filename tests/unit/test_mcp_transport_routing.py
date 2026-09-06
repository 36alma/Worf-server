"""api.v1.mcp.route.MCPTransport — HTTP method/path dispatch.

Two regressions covered here, in order of discovery:

1. A GET on the exact base MCP path (scope["path"] == "/mcp", root_path == "")
   used to fall through to a legacy `path == "/"` check that only ever matched
   requests forwarded through the `Mount`, never the `Route("/mcp", ...)`
   registered ahead of it in main.py — so every real client's GET 405'd
   unconditionally, regardless of what it sent.

2. Routing GET to the modern Streamable HTTP handler (`_handle_streamable`)
   "fixed" that, but Worf runs the SDK's session manager `stateless=True` — the
   SDK's GET handler unconditionally opens a long-lived, keep-alive SSE stream
   for server-initiated pushes, and in stateless mode nothing can ever write to
   it. The client got a 200 that then hung forever, which is how "connection
   timed out after 30000ms" showed up live. GET must get a fast, explicit 405
   instead (RFC-permitted: "MAY return 405 if the server does not offer an SSE
   stream at this endpoint") — POST is what the client actually needs to work.

POST and DELETE are single request/response cycles (no cross-request session
state needed), so routing them to `_handle_streamable` is fine and unaffected.
"""
import asyncio
import importlib

from conftest import _prepare_env

_prepare_env()

route = importlib.import_module("api.v1.mcp.route")


def _scope(method: str, path: str):
    return {
        "type": "http", "method": method, "path": path,
        "headers": [], "query_string": b"", "client": ("203.0.113.10", 1234),
    }


async def _drive(scope):
    events = []

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        events.append(message)

    transport = route.MCPTransport()
    await transport(scope, receive, send)
    return events


def _patch_handlers(monkeypatch):
    calls = []

    async def fake_streamable(scope, receive, send):
        calls.append("streamable")

    async def fake_sse_message(scope, receive, send):
        calls.append("sse_message")

    monkeypatch.setattr(route.MCPTransport, "_handle_streamable", staticmethod(fake_streamable))
    monkeypatch.setattr(route.MCPTransport, "_handle_sse_message", staticmethod(fake_sse_message))
    return calls


def _status(events):
    return next(e for e in events if e["type"] == "http.response.start")["status"]


def test_get_on_exact_mounted_path_returns_405_without_hanging(monkeypatch):
    # Reproduces the real request shape: Route("/mcp", ...) does not rewrite the
    # path, so scope["path"] stays "/mcp" (not "/") for this exact request.
    calls = _patch_handlers(monkeypatch)
    events = asyncio.run(_drive(_scope("GET", "/mcp")))
    assert calls == []  # never reaches the SDK's stateless GET-SSE dead end
    assert _status(events) == 405


def test_get_via_mount_rewritten_root_path_also_returns_405(monkeypatch):
    # The Mount("/mcp", ...) case: Starlette strips the prefix, so path becomes "/".
    calls = _patch_handlers(monkeypatch)
    scope = _scope("GET", "/")
    scope["root_path"] = "/mcp"
    events = asyncio.run(_drive(scope))
    assert calls == []
    assert _status(events) == 405


def test_post_on_exact_mounted_path_reaches_streamable_handler(monkeypatch):
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("POST", "/mcp")))
    assert calls == ["streamable"]


def test_delete_on_base_path_reaches_streamable_handler(monkeypatch):
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("DELETE", "/mcp")))
    assert calls == ["streamable"]


def test_post_messages_still_routes_to_legacy_sse_message_handler(monkeypatch):
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("POST", "/messages")))
    assert calls == ["sse_message"]


def test_unsupported_method_returns_405(monkeypatch):
    _patch_handlers(monkeypatch)
    events = asyncio.run(_drive(_scope("PUT", "/mcp")))
    assert _status(events) == 405
