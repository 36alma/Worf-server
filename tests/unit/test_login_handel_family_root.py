"""A natív login gyökér-family_id-t generál a refresh tokenhez (mockolt)."""
import importlib
import types
from uuid import UUID

from conftest import _prepare_env

_prepare_env()


def test_login_handel_passes_family_id(monkeypatch):
    login_handel_mod = importlib.import_module("services.auth.login.login_handel")

    captured = {}

    def _fake_refresh(ip, user_id, access_token_id, family_id=None, scopes=None):
        captured["family_id"] = family_id
        return "native-refresh-token"

    monkeypatch.setattr(login_handel_mod, "RefreshTokenCreate", _fake_refresh)
    monkeypatch.setattr(login_handel_mod, "logger", types.SimpleNamespace(debug=lambda *a, **k: None))

    handler = login_handel_mod.LoginHandel.__new__(login_handel_mod.LoginHandel)
    handler.ip = "1.2.3.4"
    handler.user_id = UUID("44444444-4444-4444-4444-444444444444")
    handler.access_token_id = UUID("55555555-5555-5555-5555-555555555555")

    token = handler._LoginHandel__refresh_token_create()

    assert token == "native-refresh-token"
    assert isinstance(captured["family_id"], UUID), "friss family_id generálva"
