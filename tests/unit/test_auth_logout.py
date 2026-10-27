"""Logout service tesztek: mindkét token visszavonása, hibás token -> 401, lejárt access token kezelése."""
import datetime
import importlib
import types

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

logout_mod = importlib.import_module("services.auth.logout.logout")
schemas_in = importlib.import_module("schemas.IN")
config = importlib.import_module("core").config


def _exp(delta_seconds):
    return int((datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(seconds=delta_seconds)).timestamp())


def _patch(monkeypatch, *, access_ok=True, refresh_ok=True, payload="default", calls=None):
    calls = calls if calls is not None else []
    if payload == "default":
        payload = {"jti": "jti-1", "exp": _exp(600)}

    def _refresh_check(ip, refresh_token, strict=True):
        if not refresh_ok:
            raise HTTPException(status_code=401)
        return lambda: True

    def _access_check(ip, access_token):
        calls.append(("access_check", access_token))
        if not access_ok:
            raise HTTPException(status_code=401)
        return lambda: True

    monkeypatch.setattr(logout_mod, "RefreshTokenCheck", _refresh_check)
    monkeypatch.setattr(logout_mod, "AccessTokenCheck", _access_check)
    monkeypatch.setattr(logout_mod.jwttokendecoded, "JWTTokenDecoded",
                        lambda ip, token, verify_exp=True: payload)

    def _access_revoked(ip, access_token_jti):
        calls.append(("access", access_token_jti))
        return lambda: True

    def _refresh_revoked(ip, refresh_token):
        calls.append(("refresh", refresh_token))
        return lambda: True

    monkeypatch.setattr(logout_mod, "AccessTokenRevoked", _access_revoked)
    monkeypatch.setattr(logout_mod, "RefreshTokenRevoked", _refresh_revoked)
    monkeypatch.setattr(logout_mod.Auth_Logout_Class, "_Auth_Logout_Class__refresh_owner",
                        lambda self: ("user-1", "family-1"))
    monkeypatch.setattr(logout_mod, "revoke_family_tokens",
                        lambda family_id, trigger_token_id: calls.append(("family", family_id)))
    monkeypatch.setattr(logout_mod, "logger", types.SimpleNamespace(
        auth=lambda *a, **k: None, error=lambda *a, **k: None))
    monkeypatch.setattr(logout_mod.Auth_Logout_Class, "_Auth_Logout_Class__security_log",
                        lambda self, user_id: calls.append(("seclog", user_id)))
    return calls


def _payload():
    return schemas_in.UserLogout.model_construct(access_token="a" * 20, refresh_token="r" * 20)


def test_logout_revokes_both_tokens(monkeypatch):
    calls = _patch(monkeypatch)
    assert logout_mod.Auth_Logout_Class(ip="127.0.0.1", user=_payload())() is True
    assert ("access", "jti-1") in calls
    assert ("refresh", "r" * 20) in calls
    assert ("family", "family-1") in calls
    assert ("seclog", "user-1") in calls


def test_logout_with_expired_access_token_still_revokes_refresh(monkeypatch):
    calls = _patch(monkeypatch, payload={"jti": "jti-1", "exp": _exp(-60)})
    assert logout_mod.Auth_Logout_Class(ip="127.0.0.1", user=_payload())() is True
    assert ("refresh", "r" * 20) in calls
    assert not any(c[0] in ("access", "access_check") for c in calls)


@pytest.mark.parametrize("kwargs", [
    {"access_ok": False}, {"refresh_ok": False}, {"payload": None}, {"payload": {"exp": _exp(60)}}])
def test_logout_invalid_token_raises_401_and_revokes_nothing(monkeypatch, kwargs):
    calls = _patch(monkeypatch, **kwargs)
    with pytest.raises(HTTPException) as exc:
        logout_mod.Auth_Logout_Class(ip="127.0.0.1", user=_payload())()
    assert exc.value.status_code == 401
    assert not any(c[0] in ("access", "refresh") for c in calls)


def test_logout_schema_requires_both_tokens():
    fields = schemas_in.UserLogout.model_fields
    assert fields["access_token"].is_required()
    assert fields["refresh_token"].is_required()
