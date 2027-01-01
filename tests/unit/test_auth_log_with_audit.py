"""Bekapcsolt audit naplónál az auth napló csak kódot és request_id-t tartalmaz (terv 5.)."""
import importlib
import logging
import uuid

import pytest

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
logger_mod = importlib.import_module("core.logger")
context = importlib.import_module("services.audit.context")


@pytest.fixture()
def records(monkeypatch):
    seen: list[tuple[str, dict]] = []
    monkeypatch.setattr(logger_mod.logger._log, "auth",
                        lambda message, extra, stack_info=False: seen.append((message, extra)), raising=False)
    return seen


def test_identifiers_are_left_out(records, monkeypatch):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", True, raising=False)
    user_id = uuid.uuid4()
    token = context.begin("203.0.113.7")
    try:
        logger_mod.logger.auth("203.0.113.7", {"event": "Login", "user_id": str(user_id), "email": "a@example.com"},
                               f"Sikertelen: a@example.com {user_id}")
        request_id = str(context.current().request_id)
    finally:
        context.end(token)
    message, extra = records[0]
    assert extra == {"event": "Login", "request_id": request_id, "ip": "-"}
    assert message == "Sikertelen: […] […]"


def test_without_audit_the_log_is_unchanged(records, monkeypatch):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", False, raising=False)
    logger_mod.logger.auth("203.0.113.7", {"event": "Login", "user_id": str(uuid.uuid4())}, "x")
    assert records[0][1]["ip"] != "-" and "user_id" in records[0][1]
