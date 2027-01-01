"""Band-parity: a natív refresh reuse a teljes family-t vonja vissza (mockolt DB)."""
import importlib
from uuid import UUID

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

token_mod = importlib.import_module("services.auth.token.token")

_FAMILY = UUID("33333333-3333-3333-3333-333333333333")
_USER = UUID("44444444-4444-4444-4444-444444444444")


class _RevokedRow:
    revoked = True
    scopes = None
    client_id = None
    family_id = _FAMILY
    session_ended_at = None
    user_id = _USER
    access_token_id = UUID("55555555-5555-5555-5555-555555555555")


class _Query:
    def __init__(self, row):
        self._row = row

    def filter(self, *a, **k):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return self._row


class _Session:
    def __init__(self, row):
        self._row = row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def query(self, *a, **k):
        return _Query(self._row)

    def commit(self):
        pass


class _UserStub:
    refresh_token = "reused-native-rt"


def test_native_reuse_triggers_family_revocation(monkeypatch):
    # RefreshTokenCheck: a sor létezik -> True (revoked-ra is True-t ad a valós kód)
    monkeypatch.setattr(token_mod, "RefreshTokenCheck",
                        lambda ip, refresh_token, strict=True: (lambda: True))
    monkeypatch.setattr(token_mod, "SessionLocal", lambda: _Session(_RevokedRow()))

    called = {}
    monkeypatch.setattr(token_mod.family_revocation, "revoke_family",
                        lambda ip, fam, uid, tid: called.update(fam=fam, uid=uid))

    tc = token_mod.Token_Class(ip="1.2.3.4", user=_UserStub())
    # NOTE: core.InvalidTokenError.__init__ maga dobja a HTTPException-t (lásd
    # core/errorhandel.py), így a `raise InvalidTokenError(...)` ténylegesen
    # HTTPException-t propagál (lásd test_band0_auth_hardening.py azonos mintáját).
    with pytest.raises(HTTPException) as exc:
        tc()
    assert exc.value.status_code == 401

    assert called.get("fam") == _FAMILY, "a teljes family visszavonása meghívva"
    assert called.get("uid") == _USER
