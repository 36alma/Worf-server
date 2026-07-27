"""Band 3 — Dynamic Client Registration (RFC 7591) egységtesztek.

A DB (SessionLocal) és a támogatott scope-lista mockolt; a validátorok valódiak.
"""
import importlib

import pytest

from conftest import _prepare_env

_prepare_env()

dcr = importlib.import_module("services.oauth.dcr")
oauth_errors = importlib.import_module("services.oauth.oauth_errors")


class _FakeDB:
    def __init__(self):
        self.added = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def add(self, row):
        self.added.append(row)

    def commit(self):
        pass


@pytest.fixture(autouse=True)
def _patch_db_and_scopes(monkeypatch):
    fake = _FakeDB()
    monkeypatch.setattr(dcr, "SessionLocal", lambda: fake)
    monkeypatch.setattr(dcr, "get_supported_scopes",
                        lambda: ["task.read", "group.create"])
    return fake


def test_confidential_registration_returns_secret():
    result = dcr.register_client("1.2.3.4", {
        "redirect_uris": ["https://cb.example/callback"],
        "client_name": "My MCP Client",
        "scope": "task.read group.create unknown.scope",
    })
    assert result["token_endpoint_auth_method"] == "client_secret_basic"
    assert result["client_secret"]  # confidential -> kap secretet
    assert result["client_secret_expires_at"] == 0
    assert result["redirect_uris"] == ["https://cb.example/callback"]
    assert result["response_types"] == ["code"]
    assert result["grant_types"] == ["authorization_code"]
    # az ismeretlen scope kiszűrve, a támogatottak megmaradnak
    assert result["scope"] == "task.read group.create"
    assert isinstance(result["client_id"], str)
    assert isinstance(result["client_id_issued_at"], int)


def test_public_registration_has_no_secret():
    result = dcr.register_client("1.2.3.4", {
        "redirect_uris": ["http://localhost:8080/cb"],
        "token_endpoint_auth_method": "none",
    })
    assert "client_secret" not in result
    assert result["token_endpoint_auth_method"] == "none"


def test_refresh_token_grant_type_preserved():
    result = dcr.register_client("1.2.3.4", {
        "redirect_uris": ["https://cb.example/callback"],
        "grant_types": ["authorization_code", "refresh_token"],
    })
    assert result["grant_types"] == ["authorization_code", "refresh_token"]


def test_missing_redirect_uris_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {"client_name": "x"})
    assert exc.value.error == dcr.INVALID_REDIRECT_URI
    assert exc.value.status_code == 400


def test_http_non_loopback_redirect_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {"redirect_uris": ["http://evil.example/cb"]})
    assert exc.value.error == dcr.INVALID_REDIRECT_URI


def test_redirect_with_fragment_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {"redirect_uris": ["https://cb.example/cb#frag"]})
    assert exc.value.error == dcr.INVALID_REDIRECT_URI


def test_relative_redirect_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {"redirect_uris": ["/callback"]})
    assert exc.value.error == dcr.INVALID_REDIRECT_URI


def test_bad_auth_method_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {
            "redirect_uris": ["https://cb.example/cb"],
            "token_endpoint_auth_method": "private_key_jwt"})
    assert exc.value.error == dcr.INVALID_CLIENT_METADATA


def test_unsupported_grant_type_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {
            "redirect_uris": ["https://cb.example/cb"],
            "grant_types": ["client_credentials"]})
    assert exc.value.error == dcr.INVALID_CLIENT_METADATA


def test_grant_types_without_authorization_code_rejected():
    with pytest.raises(oauth_errors.OAuthError) as exc:
        dcr.register_client("1.2.3.4", {
            "redirect_uris": ["https://cb.example/cb"],
            "grant_types": ["refresh_token"]})
    assert exc.value.error == dcr.INVALID_CLIENT_METADATA
