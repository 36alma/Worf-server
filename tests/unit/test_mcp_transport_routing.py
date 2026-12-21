"""api.v1.mcp.route.MCPTransport — HTTP method/path dispatch.

GET on the base path opens the legacy SSE transport, POST goes to Streamable HTTP
(or to the SSE message handler under /messages), other methods get a 405.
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

    async def fake_sse(scope, receive, send):
        calls.append("sse")

    monkeypatch.setattr(route.MCPTransport, "_handle_sse", staticmethod(fake_sse))
    monkeypatch.setattr(route.MCPTransport, "_handle_streamable", staticmethod(fake_streamable))
    monkeypatch.setattr(route.MCPTransport, "_handle_sse_message", staticmethod(fake_sse_message))
    return calls


def _status(events):
    return next(e for e in events if e["type"] == "http.response.start")["status"]


def test_get_on_exact_mounted_path_reaches_sse_handler(monkeypatch):
    # Route("/mcp", ...) does not rewrite the path, so scope["path"] stays "/mcp".
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("GET", "/mcp")))
    assert calls == ["sse"]


def test_get_via_mount_rewritten_root_path_also_reaches_sse_handler(monkeypatch):
    # The Mount("/mcp", ...) case: Starlette strips the prefix, so path becomes "/".
    calls = _patch_handlers(monkeypatch)
    scope = _scope("GET", "/")
    scope["root_path"] = "/mcp"
    asyncio.run(_drive(scope))
    assert calls == ["sse"]


def test_post_on_exact_mounted_path_reaches_streamable_handler(monkeypatch):
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("POST", "/mcp")))
    assert calls == ["streamable"]


def test_delete_on_base_path_returns_405(monkeypatch):
    # The server is stateless: there is no session to delete.
    calls = _patch_handlers(monkeypatch)
    events = asyncio.run(_drive(_scope("DELETE", "/mcp")))
    assert calls == []
    assert _status(events) == 405


def test_post_messages_still_routes_to_legacy_sse_message_handler(monkeypatch):
    calls = _patch_handlers(monkeypatch)
    asyncio.run(_drive(_scope("POST", "/messages")))
    assert calls == ["sse_message"]


def test_unsupported_method_returns_405(monkeypatch):
    _patch_handlers(monkeypatch)
    events = asyncio.run(_drive(_scope("PUT", "/mcp")))
    assert _status(events) == 405
