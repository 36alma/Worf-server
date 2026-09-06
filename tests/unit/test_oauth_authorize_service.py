"""Band 1 — /oauth/authorize üzleti logika (validáció + code kiadás)."""
import importlib
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest

from conftest import _prepare_env

_prepare_env()

oauth_errors = importlib.import_module("services.oauth.oauth_errors")
client_validation = importlib.import_module("services.oauth.client_validation")
authorize_service = importlib.import_module("services.oauth.authorize_service")
pkce = importlib.import_module("services.oauth.pkce")

_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
_CHALLENGE = pkce.compute_s256_challenge(_VERIFIER)


def _client():
    return client_validation.LoadedClient(
        db_id=UUID("22222222-2222-2222-2222-222222222222"),
        client_id="cid-123", name="Test Client", secret_hash="h",
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code", "refresh_token"], scopes=[],
        token_endpoint_auth_method="client_secret_post", is_public=False)


def _patch_load(monkeypatch, client):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: client)


def _base_params(**over):
    p = {
        "response_type": "code", "client_id": "cid-123",
        "redirect_uri": "https://cb.example/callback",
        "code_challenge": _CHALLENGE, "code_challenge_method": "S256",
        "scope": "task.read", "state": "xyz", "resource": "https://api.example",
    }
    p.update(over)
    return p


def test_prepare_happy_path(monkeypatch):
    _patch_load(monkeypatch, _client())
    captured = {}
    monkeypatch.setattr(authorize_service.store, "create_authorization_request",
                        lambda data: captured.update(data) or "req-1")
    rid, client, scopes = authorize_service.prepare_authorization_request(
        "1.2.3.4", **_base_params())
    assert rid == "req-1"
    assert captured["status"] == "pending_login"
    assert captured["client_id"] == "cid-123"
    assert captured["scope"] == ["task.read"]
    assert captured["code_challenge"] == _CHALLENGE


def test_prepare_unknown_client_page_error(monkeypatch):
    _patch_load(monkeypatch, None)
    with pytest.raises(authorize_service.AuthorizePageError):
        authorize_service.prepare_authorization_request("1.2.3.4", **_base_params())


def test_prepare_bad_redirect_page_error(monkeypatch):
    _patch_load(monkeypatch, _client())
    with pytest.raises(authorize_service.AuthorizePageError):
        authorize_service.prepare_authorization_request(
            "1.2.3.4", **_base_params(redirect_uri="https://evil/cb"))


def test_prepare_bad_response_type_redirects(monkeypatch):
    _patch_load(monkeypatch, _client())
    with pytest.raises(authorize_service.AuthorizeRedirectError) as exc:
        authorize_service.prepare_authorization_request(
            "1.2.3.4", **_base_params(response_type="token"))
    assert exc.value.error == oauth_errors.UNSUPPORTED_RESPONSE_TYPE
    q = parse_qs(urlparse(exc.value.url()).query)
    assert q["error"] == [oauth_errors.UNSUPPORTED_RESPONSE_TYPE]
    assert q["state"] == ["xyz"]


def test_prepare_missing_pkce_redirects(monkeypatch):
    _patch_load(monkeypatch, _client())
    with pytest.raises(authorize_service.AuthorizeRedirectError) as exc:
        authorize_service.prepare_authorization_request(
            "1.2.3.4", **_base_params(code_challenge=None))
    assert exc.value.error == oauth_errors.INVALID_REQUEST


def test_prepare_plain_pkce_rejected(monkeypatch):
    _patch_load(monkeypatch, _client())
    with pytest.raises(authorize_service.AuthorizeRedirectError) as exc:
        authorize_service.prepare_authorization_request(
            "1.2.3.4", **_base_params(code_challenge_method="plain"))
    assert exc.value.error == oauth_errors.INVALID_REQUEST


def test_issue_code_happy(monkeypatch):
    req = {
        "status": "pending_consent", "user_id": "u-1", "client_id": "cid-123",
        "redirect_uri": "https://cb.example/callback", "code_challenge": _CHALLENGE,
        "scope": ["task.read"], "resource": "https://api.example", "state": "xyz",
    }
    monkeypatch.setattr(authorize_service.store, "get_authorization_request", lambda rid: req)
    monkeypatch.setattr(authorize_service.store, "create_authorization_code",
                        lambda data, ttl: "THE-CODE")
    monkeypatch.setattr(authorize_service.store, "delete_authorization_request", lambda rid: None)
    url = authorize_service.issue_code("1.2.3.4", "req-1")
    q = parse_qs(urlparse(url).query)
    assert q["code"] == ["THE-CODE"]
    assert q["state"] == ["xyz"]


def test_issue_code_invalid_status(monkeypatch):
    monkeypatch.setattr(authorize_service.store, "get_authorization_request",
                        lambda rid: {"status": "pending_login"})
    with pytest.raises(authorize_service.AuthorizePageError):
        authorize_service.issue_code("1.2.3.4", "req-1")


def test_deny_redirect_url():
    url = authorize_service.deny_redirect_url(
        {"redirect_uri": "https://cb.example/callback", "state": "xyz"})
    q = parse_qs(urlparse(url).query)
    assert q["error"] == [oauth_errors.ACCESS_DENIED]
    assert q["state"] == ["xyz"]


# --- RFC 9207: `iss` must be present on every authorization response redirect ---

def test_issue_code_includes_iss(monkeypatch):
    req = {
        "status": "pending_consent", "user_id": "u-1", "client_id": "cid-123",
        "redirect_uri": "https://cb.example/callback", "code_challenge": _CHALLENGE,
        "scope": ["task.read"], "resource": "https://api.example", "state": "xyz",
    }
    monkeypatch.setattr(authorize_service.store, "get_authorization_request", lambda rid: req)
    monkeypatch.setattr(authorize_service.store, "create_authorization_code",
                        lambda data, ttl: "THE-CODE")
    monkeypatch.setattr(authorize_service.store, "delete_authorization_request", lambda rid: None)
    url = authorize_service.issue_code("1.2.3.4", "req-1")
    q = parse_qs(urlparse(url).query)
    assert q["iss"] == [authorize_service.config.OAUTH_ISSUER]


def test_deny_redirect_url_includes_iss():
    url = authorize_service.deny_redirect_url(
        {"redirect_uri": "https://cb.example/callback", "state": "xyz"})
    q = parse_qs(urlparse(url).query)
    assert q["iss"] == [authorize_service.config.OAUTH_ISSUER]


def test_authorize_redirect_error_includes_iss(monkeypatch):
    _patch_load(monkeypatch, _client())
    with pytest.raises(authorize_service.AuthorizeRedirectError) as exc:
        authorize_service.prepare_authorization_request(
            "1.2.3.4", **_base_params(response_type="token"))
    q = parse_qs(urlparse(exc.value.url()).query)
    assert q["iss"] == [authorize_service.config.OAUTH_ISSUER]


# --- CIMD (Fázis 3, FK-probléma megoldva): a CIMD-kliensek (URL client_id) ugyanazon a
# szerződésen mennek végig, mint a DCR/kézi kliensek -- nincs authorize-időbeli
# külön-elutasítás (ld. docs/oauth_cimd_migration_terv_hu.md, 3. fejezet) ---

def _cimd_client():
    return client_validation.LoadedClient(
        db_id=UUID("55555555-5555-5555-5555-555555555555"),
        client_id="https://client.example/oauth-client.json", name="CIMD Client",
        secret_hash=None,
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code", "refresh_token"], scopes=[],
        token_endpoint_auth_method="none", is_public=True)


def test_prepare_succeeds_for_cimd_client(monkeypatch):
    _patch_load(monkeypatch, _cimd_client())
    captured = {}
    monkeypatch.setattr(authorize_service.store, "create_authorization_request",
                        lambda data: captured.update(data) or "req-1")
    rid, client, scopes = authorize_service.prepare_authorization_request(
        "1.2.3.4", **_base_params(client_id="https://client.example/oauth-client.json"))
    assert rid == "req-1"
    assert client.client_id == "https://client.example/oauth-client.json"
    assert captured["client_id"] == "https://client.example/oauth-client.json"
