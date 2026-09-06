"""api.v1.oauth.metadata_route — RFC 8414 (authorization server) / RFC 9728
(protected resource) discovery endpoints.

Every value must come from `config` (OAUTH_ISSUER / OAUTH_RESOURCE_URI) — no
hardcoded/placeholder URLs — so the assertions compare directly against config.
"""
import importlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

metadata_route = importlib.import_module("api.v1.oauth.metadata_route")
config = importlib.import_module("core.config").config


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(metadata_route.app)
    return TestClient(app)


def test_protected_resource_metadata_matches_config():
    response = _client().get("/.well-known/oauth-protected-resource")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert body["resource"] == config.OAUTH_RESOURCE_URI
    assert "#" not in body["resource"]
    assert body["authorization_servers"] == [config.OAUTH_ISSUER]
    assert len(body["authorization_servers"]) >= 1
    assert body["bearer_methods_supported"] == ["header"]
    assert isinstance(body["scopes_supported"], list)


def test_authorization_server_metadata_matches_config():
    response = _client().get("/.well-known/oauth-authorization-server")

    assert response.status_code == 200
    body = response.json()
    base = config.OAUTH_ISSUER.rstrip("/")
    assert body["issuer"] == config.OAUTH_ISSUER
    assert body["authorization_endpoint"] == f"{base}/oauth/authorize"
    assert body["token_endpoint"] == f"{base}/oauth/token"
    assert body["code_challenge_methods_supported"] == ["S256"]
    assert "authorization_code" in body["grant_types_supported"]
    if config.OAUTH_DCR_ENABLED:
        assert body["registration_endpoint"] == f"{base}/oauth/register"
    else:
        assert "registration_endpoint" not in body


def test_mcp_well_known_points_at_issuer_mcp_path():
    response = _client().get("/.well-known/mcp")

    assert response.status_code == 200
    base = config.OAUTH_ISSUER.rstrip("/")
    assert response.json() == {"mcpServers": {"worf": {"url": f"{base}/mcp"}}}
