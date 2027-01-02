"""Adatexport kérése az appból és az alias-keresés auditja."""
import importlib
import uuid
from types import SimpleNamespace

import pytest

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
gdpr = importlib.import_module("services.security.gdpr")
script = importlib.import_module("scripts.log_user_alias")
Action = importlib.import_module("services.audit.actions").AuditAction

USER = uuid.uuid4()


@pytest.fixture()
def recorded(monkeypatch):
    calls: list[tuple] = []
    for module in (gdpr, script):
        monkeypatch.setattr(module.audit if module is gdpr else module, "record_now",
                            lambda action, **fields: calls.append((action, fields)))
    monkeypatch.setattr(gdpr.sessions, "current_session", lambda ip, bearer: SimpleNamespace(user_id=USER))
    return calls


def test_request_is_recorded_for_the_caller(recorded, monkeypatch):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", True, raising=False)
    gdpr.request_export("x", "token")
    assert recorded == [(Action.GDPR_EXPORT_REQUESTED, {"actor": USER, "target": USER})]


def test_without_audit_the_user_is_told_to_write(recorded, monkeypatch):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", False, raising=False)
    with pytest.raises(Exception) as error:
        gdpr.request_export("x", "token")
    assert error.value.status_code == 422 and core.config.SUPPORT_MAIL in error.value.detail
    assert not recorded


def test_alias_lookup_is_audited_without_free_text(recorded, monkeypatch):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", True, raising=False)
    monkeypatch.setattr(script.logger, "flush", lambda: True)
    assert script.main([str(USER), "--reason", "bejelentés"]) == 0
    action, fields = recorded[0]
    assert action == Action.AUDIT_ALIAS_LOOKUP
    assert fields == {"actor_type": "cli", "target": USER, "outcome": "success"}
