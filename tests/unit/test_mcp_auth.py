"""Unit tests for services.mcp.auth.require_mcp_identity() and the
AuthContextMiddleware wiring fix in api.v1.mcp.route."""
import asyncio
import importlib
from uuid import UUID

import pytest

from conftest import _prepare_env

_prepare_env()

mcp_auth = importlib.import_module("services.mcp.auth")
auth_context = importlib.import_module("mcp.server.auth.middleware.auth_context")
bearer_auth = importlib.import_module("mcp.server.auth.middleware.bearer_auth")
provider = importlib.import_module("mcp.server.auth.provider")

_USER_ID = UUID("11111111-1111-1111-1111-111111111111")


@pytest.fixture(autouse=True)
def _reset_auth_context():
    token = auth_context.auth_context_var.set(None)
    yield
    auth_context.auth_context_var.reset(token)


def _set_authenticated_user(client_id: str, claims: dict | None = None, scopes: list | None = None):
    access_token = provider.AccessToken(
        token=client_id, client_id=client_id, scopes=scopes or [], subject=client_id,
        claims=claims,
    )
    user = bearer_auth.AuthenticatedUser(access_token)
    auth_context.auth_context_var.set(user)


def test_require_mcp_identity_returns_user_id_and_ip():
    _set_authenticated_user(str(_USER_ID), claims={"ip": "203.0.113.10"})

    identity = mcp_auth.require_mcp_identity()

    assert identity.user_id == _USER_ID
    assert identity.ip == "203.0.113.10"


def test_require_mcp_identity_defaults_ip_when_claims_missing():
    _set_authenticated_user(str(_USER_ID), claims=None)

    identity = mcp_auth.require_mcp_identity()

    assert identity.user_id == _USER_ID
    assert identity.ip == "Unknown"


def test_require_mcp_identity_defaults_ip_when_not_a_string():
    _set_authenticated_user(str(_USER_ID), claims={"ip": 12345})

    identity = mcp_auth.require_mcp_identity()

    assert identity.ip == "Unknown"


def test_require_mcp_identity_raises_when_no_authenticated_user():
    with pytest.raises(Exception):  # AuthenticationError raises HTTPException
        mcp_auth.require_mcp_identity()


def test_require_mcp_identity_raises_when_client_id_not_uuid():
    _set_authenticated_user("not-a-uuid", claims={"ip": "203.0.113.10"})

    with pytest.raises(Exception):
        mcp_auth.require_mcp_identity()


# --- OAuth 2.1 scope-enforcement: MCPIdentity.scopes / enforce_scope ---

def test_require_mcp_identity_extracts_scopes_and_enforce_scope():
    _set_authenticated_user(
        str(_USER_ID), claims={"ip": "203.0.113.10", "enforce_scope": True},
        scopes=["group.post.read", "post.get.global"])

    identity = mcp_auth.require_mcp_identity()

    assert identity.enforce_scope is True
    assert identity.scopes == frozenset({"group.post.read", "post.get.global"})


def test_require_mcp_identity_defaults_no_scope_enforcement_for_native_token():
    _set_authenticated_user(str(_USER_ID), claims={"ip": "203.0.113.10"})

    identity = mcp_auth.require_mcp_identity()

    assert identity.enforce_scope is False
    assert identity.scopes == frozenset()


def test_auth_context_middleware_populates_context_for_downstream_app():
    """Regression test for the wiring fix: AuthContextMiddleware must be
    present between BearerAuthASGIMiddleware and MCPTransport so that
    get_access_token() works inside a tool call."""
    seen = {}

    async def stub_app(scope, receive, send):
        seen["token"] = auth_context.get_access_token()

    access_token = provider.AccessToken(
        token=str(_USER_ID), client_id=str(_USER_ID), scopes=[], subject=str(_USER_ID),
        claims={"ip": "203.0.113.10"},
    )
    user = bearer_auth.AuthenticatedUser(access_token)

    middleware = auth_context.AuthContextMiddleware(stub_app)
    scope = {"type": "http", "user": user}

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        pass

    asyncio.run(middleware(scope, receive, send))

    assert seen["token"] is not None
    assert seen["token"].client_id == str(_USER_ID)
    # contextvar must not leak past the middleware call
    assert auth_context.get_access_token() is None
