"""Unit tests for api.v1.mcp.route.BearerAuthASGIMiddleware:
- successful auth now propagates the token's `scope`/`client_id` claims (OAuth 2.1
  scope-enforcement wiring for MCP tool calls), not a hardcoded empty scope list;
- the 401 response carries a `scope` hint alongside `resource_metadata` (RFC 9728 / 6750).
"""
import asyncio
import importlib

import pytest

from conftest import _prepare_env

_prepare_env()

route = importlib.import_module("api.v1.mcp.route")
access_module = importlib.import_module("services.auth.token.access")
jwt_decoded_module = importlib.import_module("services.auth.auth_utils.jwttokendecoded")
scopes_module = importlib.import_module("services.oauth.scopes")

_USER_ID = "11111111-1111-1111-1111-111111111111"


def _scope(headers: dict[bytes, bytes] | None = None):
    return {
        "type": "http", "method": "POST",
        "headers": [(k, v) for k, v in (headers or {}).items()],
        "client": ("203.0.113.10", 1234),
    }


async def _drive(middleware, scope):
    events = []

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        events.append(message)

    await middleware(scope, receive, send)
    return events


def test_valid_token_populates_scopes_and_enforce_scope(monkeypatch):
    monkeypatch.setattr(access_module, "AccessTokenCheck", lambda ip, access_token: (lambda: True))
    monkeypatch.setattr(access_module, "AccessTokenUserID", lambda ip, access_token: _USER_ID)
    monkeypatch.setattr(
        jwt_decoded_module, "JWTTokenDecoded",
        lambda ip, token: {"scope": "group.post.read post.get.global", "client_id": "cid-123"})

    captured = {}

    async def stub_app(scope, receive, send):
        captured["user"] = scope["user"]

    middleware = route.BearerAuthASGIMiddleware(stub_app)
    scope = _scope({b"authorization": b"Bearer sometoken"})
    asyncio.run(_drive(middleware, scope))

    token = captured["user"].access_token
    assert set(token.scopes) == {"group.post.read", "post.get.global"}
    assert token.claims["enforce_scope"] is True


def test_native_token_without_client_id_disables_scope_enforcement(monkeypatch):
    monkeypatch.setattr(access_module, "AccessTokenCheck", lambda ip, access_token: (lambda: True))
    monkeypatch.setattr(access_module, "AccessTokenUserID", lambda ip, access_token: _USER_ID)
    monkeypatch.setattr(jwt_decoded_module, "JWTTokenDecoded", lambda ip, token: {"sub": _USER_ID})

    captured = {}

    async def stub_app(scope, receive, send):
        captured["user"] = scope["user"]

    middleware = route.BearerAuthASGIMiddleware(stub_app)
    scope = _scope({b"authorization": b"Bearer sometoken"})
    asyncio.run(_drive(middleware, scope))

    token = captured["user"].access_token
    assert token.scopes == []
    assert token.claims["enforce_scope"] is False


def test_missing_token_returns_401_with_resource_metadata_and_scope_hint(monkeypatch):
    monkeypatch.setattr(scopes_module, "get_supported_scopes", lambda: ["task.read", "task.write"])

    async def stub_app(scope, receive, send):
        pytest.fail("downstream app must not be called without a token")

    middleware = route.BearerAuthASGIMiddleware(stub_app)
    scope = _scope()
    events = asyncio.run(_drive(middleware, scope))

    start = next(e for e in events if e["type"] == "http.response.start")
    assert start["status"] == 401
    headers = {k: v for k, v in start["headers"]}
    www_auth = headers[b"www-authenticate"].decode()
    assert "resource_metadata=" in www_auth
    assert 'scope="task.read task.write"' in www_auth


def test_invalid_token_returns_401(monkeypatch):
    monkeypatch.setattr(scopes_module, "get_supported_scopes", lambda: [])

    def _raise(*a, **k):
        raise Exception("invalid token")
    monkeypatch.setattr(access_module, "AccessTokenCheck", _raise)

    async def stub_app(scope, receive, send):
        pytest.fail("downstream app must not be called for an invalid token")

    middleware = route.BearerAuthASGIMiddleware(stub_app)
    scope = _scope({b"authorization": b"Bearer bad"})
    events = asyncio.run(_drive(middleware, scope))

    start = next(e for e in events if e["type"] == "http.response.start")
    assert start["status"] == 401
