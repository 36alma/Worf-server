"""A régi biztonsági napló és a fájlaktivitás-napló megőrzése (sqlite)."""
import datetime
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
old_model = importlib.import_module("models.security.account_security_logs_model.account_security_logs_model")
files_model = importlib.import_module("models.files.files_audit_logs")
purge = importlib.import_module("services.security.purge")
old_service = importlib.import_module("core.security.account_protection.log.accountsecuritylogs")


@pytest.fixture()
def factory(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (user_model.User, old_model.AccountSecurityLogs, files_model.FileAuditLog):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (purge, old_service):
        monkeypatch.setattr(module, "SessionLocal", factory)
    return factory


def _old_row(days: int):
    return old_model.AccountSecurityLogs(
        user_id=uuid.uuid4(), action="LOGOUT_SUCCESS", reason="TOKEN_REVOKED", type="SUCCESS",
        created_at=datetime.datetime.now() - datetime.timedelta(days=days))


def test_expired_rows_of_both_logs_are_removed(factory, monkeypatch):
    monkeypatch.setattr(core.config, "FILES_AUDIT_RETENTION_DAYS", 30)
    now = datetime.datetime.now()
    with factory() as db:
        db.add_all([_old_row(364), _old_row(362)])
        for days in (31, 29):
            db.add(files_model.FileAuditLog(file_id=uuid.uuid4(), user_id=uuid.uuid4(), action="upload",
                                            timestamp=now - datetime.timedelta(days=days), created_at=now))
        db.commit()
    assert purge.purge_expired_activity_logs() == 2
    with factory() as db:
        assert db.query(old_model.AccountSecurityLogs).count() == 1
        assert db.query(files_model.FileAuditLog).count() == 1


@pytest.mark.parametrize("enabled, rows", [(True, 0), (False, 1)])
def test_old_table_is_written_only_without_the_audit_log(factory, monkeypatch, enabled, rows):
    monkeypatch.setattr(core.config, "AUDIT_ENABLED", enabled)
    monkeypatch.setattr(old_service, "CheckUserIdExists", lambda user_id: True)
    old_service.AccountSecurityLogsService(
        ip="203.0.113.5", user_id=str(uuid.uuid4()), action="LOGOUT_SUCCESS", reason="TOKEN_REVOKED",
        type="SUCCESS")()
    with factory() as db:
        assert db.query(old_model.AccountSecurityLogs).count() == rows
