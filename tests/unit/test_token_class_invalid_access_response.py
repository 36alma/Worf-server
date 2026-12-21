"""Token_Class: érvénytelen access token válasz -> InvalidTokenError (korábban NameError: user_id)."""
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

from services.auth.token.token import Token_Class  # noqa: E402


def test_invalid_access_token_response_raises_401(monkeypatch):
    tc = Token_Class(ip="127.0.0.1", user=SimpleNamespace(refresh_token="x", client_id="c"))
    monkeypatch.setattr(Token_Class, "_Token_Class__refresh_token_check", lambda self: True)
    monkeypatch.setattr(
        Token_Class, "_Token_Class__claim_old_refresh_token",
        lambda self: (uuid.uuid4(), uuid.uuid4(), None))
    monkeypatch.setattr(Token_Class, "_Token_Class__revoke_access_token", lambda self, i: None)
    monkeypatch.setattr(
        Token_Class, "_Token_Class__access_token_create",
        lambda self: {"id": "nem-uuid", "access_token": 123})
    with pytest.raises(HTTPException) as exc:
        tc()
    assert exc.value.status_code == 401
