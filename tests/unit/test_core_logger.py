"""core.logger: az egyedi szintek (auth/access/minutes/mail) és az IP titkosítása."""
import importlib
import io
import logging
import re
import uuid

import pytest
import requests
from fastapi import HTTPException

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


@pytest.mark.parametrize("key", ["name", "filename", "module", "args", "message", "asctime"])
def test_reserved_extra_key_is_prefixed_instead_of_raising(key, capture):
    logger_mod.logger.error(True, {key: "érték", "root": "r"}, "eredeti hiba")
    record = capture.records[0]
    assert record.getMessage() == "eredeti hiba"
    assert getattr(record, f"extra_{key}") == "érték"
    assert record.root == "r"


def test_reserved_extra_key_does_not_mask_domain_error(capture):
    errorhandel = importlib.import_module("core.errorhandel")
    with pytest.raises(HTTPException):
        errorhandel.FileAccessError(message="Mail sablonfájl nem érhető el.", extra={"filename": "verify.html"})
    assert capture.records[0].extra_filename == "verify.html"


def test_database_error_text_is_encrypted(capture):
    """A kivétel szövegében lévő e-mail (Postgres DETAIL sor) csak titkosítva kerülhet a logba."""
    errorhandel = importlib.import_module("core.errorhandel")
    text = "DETAIL:  Key (email)=(titkos@example.com) already exists."
    with pytest.raises(HTTPException):
        errorhandel.DatabaseRecordError(
            message="Integritási hiba.", extra={"error_type": "IntegrityError", "error_message": text})
    record = capture.records[0]
    assert "titkos@example.com" not in str(record.__dict__)
    assert record.error_type == "IntegrityError"
    assert importlib.import_module("core").DataEncryption().decrypt(record.error_message) == text


@pytest.mark.parametrize("key", sorted(logger_mod._ENCRYPTED_EXTRA_KEYS))
@pytest.mark.parametrize("value", ["titkos@example.com", ["email: titkos@example.com"]])
def test_sensitive_extra_keys_are_encrypted(key, value, capture):
    logger_mod.logger.info(True, {key: value}, "x")
    assert "titkos@example.com" not in str(capture.records[0].__dict__)


def test_missing_sensitive_value_stays_none(capture):
    logger_mod.logger.info(True, {"telegram_id": None}, "x")
    assert capture.records[0].telegram_id is None


def test_sensitive_value_is_redacted_when_encryption_fails(capture, monkeypatch):
    def boom(_value: str) -> str:
        raise RuntimeError("titkosítási hiba")

    monkeypatch.setattr(logger_mod, "_encrypt_ip", boom)
    logger_mod.logger.info(True, {"error_message": "titkos@example.com"}, "x")
    assert capture.records[0].error_message == "[REDACTED]"


def test_engine_hides_query_parameters():
    assert importlib.import_module("db.session").engine.hide_parameters is True


USER_ID = "040d6733-8b5b-4796-8857-93005b9529f3"


def test_user_alias_is_stable_and_hides_the_id():
    alias = logger_mod.user_alias(uuid.UUID(USER_ID))
    assert re.fullmatch(r"u_[0-9a-f]{16}", alias)
    assert alias == logger_mod.user_alias(USER_ID) == logger_mod.user_alias(USER_ID.upper())
    assert alias == logger_mod.user_alias(alias)  # kétszer alkalmazva sem változik
    assert alias != logger_mod.user_alias(uuid.uuid4())


def test_user_alias_depends_on_the_secret_key(monkeypatch):
    before = logger_mod.user_alias(USER_ID)
    monkeypatch.setattr(logger_mod, "_alias_key", b"masik kulcs")
    assert logger_mod.user_alias(USER_ID) != before


@pytest.mark.parametrize("value", [USER_ID, uuid.UUID(USER_ID), [USER_ID], str([uuid.UUID(USER_ID)])])
@pytest.mark.parametrize("key", sorted(logger_mod._USER_ID_EXTRA_KEYS))
def test_user_ids_are_aliased_in_every_field(key, value, capture):
    logger_mod.logger.info(True, {key: value}, "x")
    record = capture.records[0]
    assert USER_ID not in str(record.__dict__)
    assert logger_mod.user_alias(USER_ID) in str(getattr(record, key))


@pytest.mark.parametrize("value", [None, "None", "-"])
def test_missing_user_id_is_kept(value, capture):
    logger_mod.logger.info(True, {"user_id": value}, "x")
    assert capture.records[0].user_id == value


def test_other_ids_stay_readable(capture):
    logger_mod.logger.info(True, {"group_id": USER_ID}, "x")
    assert capture.records[0].group_id == USER_ID


def test_user_alias_failure_gives_redacted(capture, monkeypatch):
    def boom(_value: str) -> str:
        raise RuntimeError("hash hiba")

    monkeypatch.setattr(logger_mod, "_alias_digest", boom)
    logger_mod.logger.info(True, {"user_id": USER_ID}, "x")
    assert capture.records[0].user_id == "[REDACTED]"


@pytest.mark.parametrize("fails", [False, True])
def test_flush_reports_whether_loki_received_the_lines(fails, monkeypatch):
    [handler] = [h for h in logger_mod.logger._log.handlers if isinstance(h, logger_mod.LokiLoggerHandler)]
    sent: list[str] = []

    def send(data: str) -> None:
        if fails:
            raise requests.RequestException("Loki nem elérhető")
        sent.append(data)

    monkeypatch.setattr(handler.request, "send", send)
    logger_mod.logger.auth(True, {}, "flush-teszt")
    assert logger_mod.logger.flush() is not fails
    assert ("flush-teszt" in "".join(sent)) is not fails


def test_console_shows_problems_only_until_startup_finishes():
    log = logger_mod.logger._log
    handlers = list(log.handlers)
    stream = io.StringIO()
    instance = logger_mod.Logger()
    instance._console.setStream(stream)
    try:
        instance.info(True, {}, "tájékoztatás")
        instance.warning(True, {"error_type": "ValueError", "error_message": "titkos@example.com"}, "hibás beállítás")
        instance.startup_finished()
        instance.error(True, {}, "futás közbeni hiba")
    finally:
        log.handlers[:] = handlers
    assert stream.getvalue() == "WARNING: hibás beállítás (ValueError)\n"
