"""core.logger: az egyedi szintek (auth/access/minutes/mail) és az IP titkosítása."""
import importlib
import logging

import pytest

from conftest import _prepare_env

_prepare_env()

logger_mod = importlib.import_module("core.logger")


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=1)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture()
def capture():
    handler = _Capture()
    log = logger_mod.logger._log
    log.addHandler(handler)
    yield handler
    log.removeHandler(handler)


@pytest.mark.parametrize("level", ["auth", "access", "minutes", "mail", "error", "warning", "info", "debug"])
def test_every_level_accepts_ip_extra_msg(level, capture):
    getattr(logger_mod.logger, level)(True, {"k": "v"}, "üzenet")  # nem dobhat TypeError-t


@pytest.mark.parametrize("level", ["auth", "access", "minutes", "mail"])
def test_custom_levels_write_message(level, capture):
    getattr(logger_mod.logger, level)(True, {}, "egyedi szint")
    assert [r.getMessage() for r in capture.records] == ["egyedi szint"]


def test_ip_placeholder_is_not_encrypted(capture):
    logger_mod.logger.info(True, {}, "x")
    assert capture.records[0].ip == "-"


def test_ip_is_encrypted_in_log_record(capture):
    logger_mod.logger.info("203.0.113.7", {}, "x")
    value = capture.records[0].ip
    assert value != "203.0.113.7"
    assert "203.0.113.7" not in value


def test_ip_encryption_failure_gives_redacted_and_never_raises(capture, monkeypatch):
    def boom(_ip: str) -> str:
        raise RuntimeError("titkosítási hiba")

    monkeypatch.setattr(logger_mod, "_encrypt_ip", boom)
    logger_mod.logger.auth("203.0.113.7", {}, "x")
    assert capture.records[0].ip == "[REDACTED]"
