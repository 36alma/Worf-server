"""User.getalluseradminpanel: a hiányzó szerepkör (404) None role_name-et ad, más HTTP hiba tovább dobódik."""
import importlib
from uuid import uuid4

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

user_mod = importlib.import_module("services.user.user")


class _FakeUserID:
    def encode(self, user_id):
        return "enc"


def _patch(monkeypatch, role_name_impl):
    uid = uuid4()
    monkeypatch.setattr(user_mod, "GetAllUserID", lambda ip, limit: [uid])
    monkeypatch.setattr(user_mod, "UserID", _FakeUserID)
    monkeypatch.setattr(user_mod, "GetUserFullName", lambda ip, user_id: "Teszt Elek")
    monkeypatch.setattr(user_mod, "GetUserRoleName", role_name_impl)
    monkeypatch.setattr(user_mod, "GetUserEmail", lambda ip, user_id: "a@b.hu")
    monkeypatch.setattr(user_mod, "GetUserIsActive", lambda ip, user_id: True)


def test_missing_role_gives_none(monkeypatch):
    def _raise(ip, user_id):
        raise HTTPException(status_code=404, detail="Record not found.")

    _patch(monkeypatch, _raise)
    result = user_mod.User.getalluseradminpanel("127.0.0.1", 10)
    assert result[0]["role_name"] is None


def test_other_http_error_is_propagated(monkeypatch):
    def _raise(ip, user_id):
        raise HTTPException(status_code=500, detail="Database error.")

    _patch(monkeypatch, _raise)
    with pytest.raises(HTTPException) as exc:
        user_mod.User.getalluseradminpanel("127.0.0.1", 10)
    assert exc.value.status_code == 500
