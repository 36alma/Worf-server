"""Band 1 — /oauth/token grant-feldolgozás (authorization_code) egységtesztek.

A DB/store/issuance mockolt; a PKCE valódi (RFC 7636 tesztvektor).
"""
import importlib
from uuid import UUID

import pytest

from conftest import _prepare_env

_prepare_env()

pkce = importlib.import_module("services.oauth.pkce")
oauth_errors = importlib.import_module("services.oauth.oauth_errors")
client_validation = importlib.import_module("services.oauth.client_validation")
token_grant = importlib.import_module("services.oauth.token_grant")

_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
_CHALLENGE = pkce.compute_s256_challenge(_VERIFIER)
_USER_ID = "11111111-1111-1111-1111-111111111111"


def _client(is_public=False):
    return client_validation.LoadedClient(
        db_id=UUID("22222222-2222-2222-2222-222222222222"),
        client_id="cid-123",
        name="Test Client",
        secret_hash=None if is_public else "argon2-hash",
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code", "refresh_token"],
        scopes=[],
        token_endpoint_auth_method="none" if is_public else "client_secret_post",
        is_public=is_public,
    )


def _stored(**over):
    base = {
        "client_id": "cid-123",
        "redirect_uri": "https://cb.example/callback",
        "code_challenge": _CHALLENGE,
        "scope": ["task.read"],
        "resource": "https://api.example",
        "user_id": _USER_ID,
    }
    base.update(over)
    return base


def _patch(monkeypatch, *, client, stored, check=True):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: client)
    monkeypatch.setattr(token_grant.store, "consume_authorization_code", lambda code: stored)

    class _PM:
        def Check(self, a, b):
            return check
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    sentinel = {"access_token": "AT", "refresh_token": "RT", "token_type": "Bearer"}
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: {**sentinel, "_kw": kw})
    return sentinel


def _params(**over):
    p = {
        "grant_type": "authorization_code",
        "code": "the-code",
        "redirect_uri": "https://cb.example/callback",
        "code_verifier": _VERIFIER,
        "client_id": "cid-123",
        "client_secret": "s3cret",
    }
    p.update(over)
    return p


def test_authorization_code_happy_path(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored())
    result = token_grant.handle_token_request("1.2.3.4", _params())
    assert result["access_token"] == "AT"
    assert result["_kw"]["user_id"] == UUID(_USER_ID)
    assert result["_kw"]["scopes"] == ["task.read"]
    assert result["_kw"]["audience"] == "https://api.example"


def test_public_client_no_secret_ok(monkeypatch):
    _patch(monkeypatch, client=_client(is_public=True), stored=_stored(), check=False)
    result = token_grant.handle_token_request("1.2.3.4", _params(client_secret=None))
    assert result["access_token"] == "AT"


def test_confidential_bad_secret_invalid_client(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored(), check=False)
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", _params())
    assert exc.value.error == oauth_errors.INVALID_CLIENT
    assert exc.value.status_code == 401


def test_unknown_code_invalid_grant(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=None)
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", _params())
    assert exc.value.error == oauth_errors.INVALID_GRANT


def test_pkce_mismatch_invalid_grant(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored(code_challenge="A" * 43))
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", _params())
    assert exc.value.error == oauth_errors.INVALID_GRANT


def test_redirect_uri_mismatch_invalid_grant(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored(redirect_uri="https://evil/cb"))
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", _params())
    assert exc.value.error == oauth_errors.INVALID_GRANT


def test_code_bound_to_other_client_invalid_grant(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored(client_id="other-client"))
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", _params())
    assert exc.value.error == oauth_errors.INVALID_GRANT


def test_unsupported_grant_type(monkeypatch):
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", {"grant_type": "password"})
    assert exc.value.error == oauth_errors.UNSUPPORTED_GRANT_TYPE


# --- Band 4: refresh-reuse -> family revocation dispatch (mockolt DB) ---

class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *a, **k):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return self._result


class _FakeSession:
    def __init__(self, result):
        self._result = result

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def query(self, *a, **k):
        return _FakeQuery(self._result)

    def commit(self):
        pass


class _RevokedRow:
    revoked = True
    family_id = UUID("33333333-3333-3333-3333-333333333333")
    user_id = UUID("44444444-4444-4444-4444-444444444444")
    access_token_id = UUID("55555555-5555-5555-5555-555555555555")


def test_refresh_reuse_triggers_family_revocation(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: _FakeSession(_RevokedRow()))

    called: dict = {}
    monkeypatch.setattr(token_grant, "revoke_family",
                        lambda ip, fam, uid, tid: called.update(fam=fam, uid=uid, tid=tid))

    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", {
            "grant_type": "refresh_token", "refresh_token": "reused-rt",
            "client_id": "cid-123", "client_secret": "s3cret"})
    # reuse -> invalid_grant ÉS a teljes family visszavonása meghívva a helyes azonosítókkal
    assert exc.value.error == oauth_errors.INVALID_GRANT
    assert called["fam"] == _RevokedRow.family_id
    assert called["uid"] == _RevokedRow.user_id
