"""End-to-end RFC 9728 discovery coverage against the real app (routers, middleware
stack, lifespan) — the pieces a per-module unit test can't exercise together:

- `/.well-known/oauth-protected-resource` is reachable through the full router stack.
- Any unauthenticated 401 gets `WWW-Authenticate: Bearer resource_metadata="..."` from
  `SecurityHeadersMiddleware`'s generic fallback (main.py), pointing at that same URL —
  unless a handler already set its own (MCP's BearerAuthASGIMiddleware, which also adds
  a `scope` hint; see test_mcp_bearer_middleware.py for that unit-level coverage).
"""
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from core.config import config


@pytest.mark.integration
def test_protected_resource_metadata_reachable_end_to_end(client) -> None:
    response = client.get("/.well-known/oauth-protected-resource")

    assert response.status_code == 200
    body = response.json()
    assert body["resource"] == config.OAUTH_RESOURCE_URI
    assert body["authorization_servers"] == [config.OAUTH_ISSUER]


@pytest.mark.integration
def test_generic_401_gets_resource_metadata_hint(app) -> None:
    # No production route conveniently 401s without touching DB/Redis (permission
    # checks and rate limiting sit in front of them) — a throwaway route isolates
    # the SecurityHeadersMiddleware fallback itself, which is what's under test.
    @app.get("/__test_only/unauthenticated")
    def _raise_401():  # pyright: ignore[reportUnusedFunction]
        raise HTTPException(status_code=401, detail="Authentication failed.")

    with TestClient(app) as test_client:
        response = test_client.get("/__test_only/unauthenticated")

    assert response.status_code == 401
    www_auth = response.headers["www-authenticate"]
    assert www_auth == (
        f'Bearer resource_metadata="{config.API_URL}/.well-known/oauth-protected-resource"')


@pytest.mark.integration
def test_mcp_401_keeps_its_own_www_authenticate(client) -> None:
    response = client.get("/mcp")

    assert response.status_code == 401
    www_auth = response.headers["www-authenticate"]
    assert "resource_metadata=" in www_auth
    assert config.API_URL in www_auth
