"""Band 1 — /oauth/token grant-feldolgozás (authorization_code) egységtesztek.

A DB/store/issuance mockolt; a PKCE valódi (RFC 7636 tesztvektor).
"""
import datetime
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


# --- RFC 8707: `resource` at the token endpoint must match the authorize-time value ---

def test_matching_resource_param_ok(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored())
    result = token_grant.handle_token_request(
        "1.2.3.4", _params(resource="https://api.example"))
    assert result["access_token"] == "AT"


def test_mismatched_resource_param_invalid_target(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored())
    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request(
            "1.2.3.4", _params(resource="https://other.example"))
    assert exc.value.error == oauth_errors.INVALID_TARGET


def test_no_resource_param_falls_back_to_stored(monkeypatch):
    _patch(monkeypatch, client=_client(), stored=_stored())
    result = token_grant.handle_token_request("1.2.3.4", _params(resource=None))
    assert result["_kw"]["audience"] == "https://api.example"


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
    session_ended_at = None
    user_id = UUID("44444444-4444-4444-4444-444444444444")
    access_token_id = UUID("55555555-5555-5555-5555-555555555555")


class _ValidRow:
    """A live (not-yet-rotated) refresh token, issued to a *different* client."""
    revoked = False
    expires_at = datetime.datetime(2999, 1, 1, tzinfo=datetime.timezone.utc)
    family_id = UUID("33333333-3333-3333-3333-333333333333")
    session_ended_at = None
    user_id = UUID("44444444-4444-4444-4444-444444444444")
    access_token_id = UUID("55555555-5555-5555-5555-555555555555")
    device_id = None
    client_id = UUID("99999999-9999-9999-9999-999999999999")
    scopes = ["task.read"]


class _ValidRowSameClient(_ValidRow):
    """Same as `_ValidRow`, but issued to the client presenting it."""
    client_id = _client().db_id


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


# --- refresh token client binding (SECURITY) ---

def test_refresh_token_wrong_client_invalid_grant(monkeypatch):
    """A refresh token issued to client X must not be redeemable by client Y,
    even when Y authenticates with its own valid credentials."""
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    fake_session = _FakeSession(_ValidRow())
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: fake_session)
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: pytest.fail("issue_token_pair must not be called"))

    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", {
            "grant_type": "refresh_token", "refresh_token": "someone-elses-rt",
            "client_id": "cid-123", "client_secret": "s3cret"})
    assert exc.value.error == oauth_errors.INVALID_GRANT
    # rejection must happen before the row is mutated (no side-effect revocation)
    assert _ValidRow.revoked is False


def test_refresh_token_matching_client_succeeds(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: _FakeSession(_ValidRowSameClient()))
    sentinel = {"access_token": "AT", "refresh_token": "RT", "token_type": "Bearer"}
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: {**sentinel, "_kw": kw})

    result = token_grant.handle_token_request("1.2.3.4", {
        "grant_type": "refresh_token", "refresh_token": "my-own-rt",
        "client_id": "cid-123", "client_secret": "s3cret"})
    assert result["access_token"] == "AT"
    assert result["_kw"]["family_id"] == _ValidRowSameClient.family_id


def test_refresh_counts_as_device_use(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: _FakeSession(_ValidRowSameClient()))
    monkeypatch.setattr(token_grant, "issue_token_pair", lambda **kw: {"access_token": "AT"})
    device_id = UUID("66666666-6666-6666-6666-666666666666")
    monkeypatch.setattr(token_grant, "_retire_access", lambda access_id: device_id)
    touched: list = []
    monkeypatch.setattr(token_grant.device, "touch", touched.append)

    token_grant.handle_token_request("1.2.3.4", {
        "grant_type": "refresh_token", "refresh_token": "my-own-rt",
        "client_id": "cid-123", "client_secret": "s3cret"})
    assert touched == [device_id]


# --- refresh grant: RFC 8707 resource + RFC 6749 §6 scope narrowing ---

def test_refresh_grant_mismatched_resource_invalid_target(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())

    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", {
            "grant_type": "refresh_token", "refresh_token": "rt",
            "client_id": "cid-123", "client_secret": "s3cret",
            "resource": "https://other.example"})
    assert exc.value.error == oauth_errors.INVALID_TARGET


def test_refresh_grant_scope_narrowing_accepted(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())

    class _RowMultiScope(_ValidRowSameClient):
        scopes = ["task.read", "offline_access"]
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: _FakeSession(_RowMultiScope()))
    sentinel = {"access_token": "AT", "refresh_token": "RT", "token_type": "Bearer"}
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: {**sentinel, "_kw": kw})

    result = token_grant.handle_token_request("1.2.3.4", {
        "grant_type": "refresh_token", "refresh_token": "rt",
        "client_id": "cid-123", "client_secret": "s3cret", "scope": "task.read"})
    assert result["_kw"]["scopes"] == ["task.read"]


def test_refresh_grant_scope_widening_rejected(monkeypatch):
    monkeypatch.setattr(client_validation, "load_client", lambda cid: _client())

    class _PM:
        def Check(self, a, b):
            return True
    monkeypatch.setattr(token_grant, "passwordmanger", _PM())
    row = _ValidRowSameClient()
    monkeypatch.setattr(token_grant, "SessionLocal", lambda: _FakeSession(row))
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: pytest.fail("issue_token_pair must not be called"))

    with pytest.raises(oauth_errors.OAuthError) as exc:
        token_grant.handle_token_request("1.2.3.4", {
            "grant_type": "refresh_token", "refresh_token": "rt",
            "client_id": "cid-123", "client_secret": "s3cret",
            "scope": "task.read admin.everything"})
    assert exc.value.error == oauth_errors.INVALID_SCOPE
    # rejection must happen before the row is mutated (no side-effect revocation)
    assert row.revoked is False
