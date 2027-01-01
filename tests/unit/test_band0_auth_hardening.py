"""Band 0 — szabványsértő auth-hibák javításának regressziós tesztjei.

Lefedi:
- Kliens auto-regisztráció megszűnése (login_handel).
- Refresh-rotáció race elleni védelem: FOR UPDATE sorzár + revoked-reuse elutasítás (token.py).
- Naive datetime javítása (jwttokenencoded exp, password_hash TokenExpireTime).

A tesztek nem igényelnek élő adatbázist: a `SessionLocal`-t mockoljuk, mint a többi unit teszt.
"""
import datetime
import importlib
import types
from uuid import UUID

import jwt as pyjwt
import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

config = importlib.import_module("core").config
token_mod = importlib.import_module("services.auth.token.token")
login_handel_mod = importlib.import_module("services.auth.login.login_handel")
jwt_encode_mod = importlib.import_module("services.auth.auth_utils.jwttokenencoded")
password_hash = importlib.import_module("core.security.password_hash")


# --------------------------------------------------------------------------- #
# SessionLocal mock infrastruktúra
# --------------------------------------------------------------------------- #
class _FakeQuery:
    def __init__(self, row, recorder):
        self._row = row
        self._rec = recorder

    def filter(self, *args, **kwargs):
        return self

    def with_for_update(self):
        self._rec["for_update"] = True
        return self

    def first(self):
        return self._row


class _FakeSession:
    def __init__(self, row, recorder):
        self._row = row
        self._rec = recorder

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def query(self, *args, **kwargs):
        return _FakeQuery(self._row, self._rec)

    def commit(self):
        self._rec["commit"] = True


def _session_factory(row, recorder):
    def factory():
        return _FakeSession(row, recorder)
    return factory


_ROW_FAMILY_ID = UUID("77777777-7777-7777-7777-777777777777")


def _refresh_row(revoked: bool, expired: bool = False):
    delta = datetime.timedelta(days=-1 if expired else 1)
    return types.SimpleNamespace(
        revoked=revoked,
        scopes=None,
        client_id=None,
        expires_at=datetime.datetime.now(config.Timezone_OBJ) + delta,
        user_id=UUID("11111111-1111-1111-1111-111111111111"),
        access_token_id=UUID("22222222-2222-2222-2222-222222222222"),
        family_id=_ROW_FAMILY_ID,
        session_ended_at=None,
    )


# --------------------------------------------------------------------------- #
# 1. Kliens auto-regisztráció megszűnt
# --------------------------------------------------------------------------- #
def test_login_handel_has_no_client_autoregistration():
    """A régi auto-create metódusok nem léteznek többé (a login-út nem hoz létre klienst)."""
    cls = login_handel_mod.LoginHandel
    assert not hasattr(cls, "_LoginHandel__save_client_id")
    assert not hasattr(cls, "_LoginHandel__generate_oauthclienname")


# --------------------------------------------------------------------------- #
# 2. Refresh-rotáció race védelem
# --------------------------------------------------------------------------- #
def _make_token_class(monkeypatch, row, recorder):
    monkeypatch.setattr(token_mod, "SessionLocal", _session_factory(row, recorder))
    monkeypatch.setattr(token_mod, "logger", types.SimpleNamespace(
        auth=lambda *a, **k: None, debug=lambda *a, **k: None))
    user = types.SimpleNamespace(refresh_token="rawtoken", client_id="c", scopes=[])
    return token_mod.Token_Class(ip="203.0.113.10", user=user)


def test_claim_old_refresh_token_uses_row_lock_and_revokes(monkeypatch):
    """Érvényes refresh: FOR UPDATE sorzár, a sor visszavonásra kerül,
    (user_id, access_id, family_id) tér vissza."""
    recorder: dict = {}
    row = _refresh_row(revoked=False)
    tc = _make_token_class(monkeypatch, row, recorder)

    user_id, access_id, family_id = tc._Token_Class__claim_old_refresh_token()

    assert recorder.get("for_update") is True          # SELECT ... FOR UPDATE
    assert recorder.get("commit") is True              # a visszavonás perzisztálódott
    assert row.revoked is True                          # a régi refresh visszavonva
    assert user_id == row.user_id
    assert access_id == row.access_token_id
    assert family_id == row.family_id


def test_claim_old_refresh_token_rejects_revoked_reuse(monkeypatch):
    """Már rotált (revoked) refresh újbóli bemutatása -> 401 (reuse elutasítás),
    és a teljes rotation family visszavonása meghívva."""
    recorder: dict = {}
    row = _refresh_row(revoked=True)
    tc = _make_token_class(monkeypatch, row, recorder)
    revoked_family: dict = {}
    monkeypatch.setattr(
        token_mod.family_revocation, "revoke_family",
        lambda ip, fam, uid, tid: revoked_family.update(fam=fam, uid=uid))

    with pytest.raises(HTTPException) as exc:
        tc._Token_Class__claim_old_refresh_token()
    assert exc.value.status_code == 401
    assert recorder.get("for_update") is True           # a záron át jutunk, csak utána bukunk
    assert revoked_family.get("fam") == row.family_id   # a teljes family visszavonása meghívva
    assert revoked_family.get("uid") == row.user_id


def test_claim_old_refresh_token_rejects_expired(monkeypatch):
    """Lejárt refresh -> 401."""
    tc = _make_token_class(monkeypatch, _refresh_row(revoked=False, expired=True), {})
    with pytest.raises(HTTPException) as exc:
        tc._Token_Class__claim_old_refresh_token()
    assert exc.value.status_code == 401


def test_claim_old_refresh_token_not_found(monkeypatch):
    """Ismeretlen refresh -> 401."""
    tc = _make_token_class(monkeypatch, None, {})
    with pytest.raises(HTTPException) as exc:
        tc._Token_Class__claim_old_refresh_token()
    assert exc.value.status_code == 401


# --------------------------------------------------------------------------- #
# 3. Naive datetime javítás
# --------------------------------------------------------------------------- #
def test_token_expire_time_is_timezone_aware():
    """A forget-password token lejárata tz-aware (nem naive) -> nincs naive/aware compare TypeError."""
    result = password_hash.passwordmanger.TokenExpireTime(15)
    assert result.tzinfo is not None


def test_jwt_access_token_exp_is_valid_future_timestamp():
    """A JWT exp helyes jövőbeli Unix timestamp (a tz-aware now-ból), a titokkal dekódolható."""
    encoded = jwt_encode_mod.JwtTokenEncoded(
        UUID("33333333-3333-3333-3333-333333333333"), "jti-value", minutes=30)
    payload = pyjwt.decode(
        encoded, config.AUTH_JWT_SECRET, algorithms=[config.AUTH_JWT_ALGORITHM])
    now = datetime.datetime.now(config.Timezone_OBJ).timestamp()
    assert payload["exp"] > now
    assert payload["exp"] <= now + 30 * 60 + 5
