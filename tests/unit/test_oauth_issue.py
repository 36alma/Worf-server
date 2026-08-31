"""issue_token_pair — refresh token csak `offline_access` scope esetén kerül kiadásra."""
import importlib
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

issue = importlib.import_module("services.oauth.issue")
client_validation = importlib.import_module("services.oauth.client_validation")

_USER_ID = UUID("11111111-1111-1111-1111-111111111111")


def _client():
    return client_validation.LoadedClient(
        db_id=UUID("22222222-2222-2222-2222-222222222222"),
        client_id="cid-123", name="Test Client", secret_hash="h",
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code", "refresh_token"], scopes=[],
        token_endpoint_auth_method="client_secret_post", is_public=False)


def _cimd_client():
    return client_validation.LoadedClient(
        db_id=UUID("44444444-4444-4444-4444-444444444444"),
        client_id="https://client.example/oauth-client.json", name="CIMD Client",
        secret_hash=None,
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code"], scopes=[],
        token_endpoint_auth_method="none", is_public=True)


def _patch_access(monkeypatch, captured=None):
    def _fake(**kw):
        if captured is not None:
            captured.update(kw)
        return {"id": UUID("33333333-3333-3333-3333-333333333333"), "access_token": "AT"}
    monkeypatch.setattr(issue, "AccessTokenCreate", _fake)


def test_no_offline_access_scope_omits_refresh_token(monkeypatch):
    _patch_access(monkeypatch)
    monkeypatch.setattr(
        issue, "RefreshTokenCreate",
        lambda **kw: (_ for _ in ()).throw(AssertionError("must not issue a refresh token")))

    result = issue.issue_token_pair(
        ip="1.2.3.4", user_id=_USER_ID, client=_client(),
        scopes=["task.read"], audience="https://api.example")
    assert result["access_token"] == "AT"
    assert "refresh_token" not in result


def test_offline_access_scope_issues_refresh_token(monkeypatch):
    _patch_access(monkeypatch)
    monkeypatch.setattr(issue, "RefreshTokenCreate", lambda **kw: "RT")

    result = issue.issue_token_pair(
        ip="1.2.3.4", user_id=_USER_ID, client=_client(),
        scopes=["task.read", "offline_access"], audience="https://api.example")
    assert result["refresh_token"] == "RT"


def test_empty_scopes_omits_refresh_token(monkeypatch):
    _patch_access(monkeypatch)
    monkeypatch.setattr(
        issue, "RefreshTokenCreate",
        lambda **kw: (_ for _ in ()).throw(AssertionError("must not issue a refresh token")))

    result = issue.issue_token_pair(
        ip="1.2.3.4", user_id=_USER_ID, client=_client(),
        scopes=[], audience="https://api.example")
    assert "refresh_token" not in result


# --------------------------------------------------------------------------- #
# CIMD (3. fázis, FK-probléma megoldása): db_client_id vs. cimd_client_id dispatch
# --------------------------------------------------------------------------- #

def test_uuid_client_passes_db_client_id_only(monkeypatch):
    captured: dict = {}
    _patch_access(monkeypatch, captured)
    monkeypatch.setattr(issue, "RefreshTokenCreate", lambda **kw: "RT")

    issue.issue_token_pair(
        ip="1.2.3.4", user_id=_USER_ID, client=_client(),
        scopes=["task.read"], audience="https://api.example")

    assert captured["db_client_id"] == UUID("22222222-2222-2222-2222-222222222222")
    assert captured["cimd_client_id"] is None


def test_cimd_client_passes_cimd_client_id_only(monkeypatch):
    captured: dict = {}
    _patch_access(monkeypatch, captured)
    monkeypatch.setattr(issue, "RefreshTokenCreate", lambda **kw: "RT")

    issue.issue_token_pair(
        ip="1.2.3.4", user_id=_USER_ID, client=_cimd_client(),
        scopes=["task.read"], audience="https://api.example")

    assert captured["db_client_id"] is None
    assert captured["cimd_client_id"] == "https://client.example/oauth-client.json"
