"""A `scripts/log_user_alias.py` CLI tesztjei in-memory sqlite adatbázison."""
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from core import DataEncryption  # noqa: E402
from core.logger import user_alias  # noqa: E402
from db.base import Base  # noqa: E402
from models import role_model, user_model  # noqa: E402
from scripts import log_user_alias as script  # noqa: E402


@pytest.fixture
def user_id(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[role_model.Role.__table__, user_model.User.__table__])
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(script, "SessionLocal", factory)
    with factory() as session:
        user = user_model.User(full_name="Kovács Anna", email="a@example.com", username="kovacsanna", password="x")
        session.add(user)
        session.commit()
        created = user.id
    yield created
    engine.dispose()


@pytest.fixture(autouse=True)
def audit(monkeypatch: pytest.MonkeyPatch):
    """A naplózott extra mezők; a Loki-küldés sikeresnek számít."""
    entries: list[dict[str, object]] = []
    monkeypatch.setattr(script.logger, "auth", lambda ip, extra, msg: entries.append(extra))
    monkeypatch.setattr(script.logger, "flush", lambda: True)
    return entries


REASON = ["--reason", "KA: hozzáférési kérelem"]


def test_user_id_to_alias_and_back(user_id, capsys):
    assert script.main([str(user_id), *REASON]) == 0
    alias = capsys.readouterr().out.strip()
    assert alias == user_alias(user_id)

    assert script.main([alias, *REASON]) == 0
    assert capsys.readouterr().out.strip() == str(user_id)


def test_unknown_alias_and_invalid_value_fail(user_id, capsys):
    assert script.main([user_alias(uuid.uuid4()), *REASON]) == 1
    assert script.main(["nem-uuid", *REASON]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("\n") == 2


def test_every_lookup_is_audited_without_raw_data(user_id, audit):
    alias = user_alias(user_id)
    unknown = user_alias(uuid.uuid4())
    script.main([str(user_id), *REASON])
    script.main([alias, *REASON])
    script.main([unknown, *REASON])

    assert [(e["direction"], e["user_id"], e["found"]) for e in audit] == [
        ("user_to_alias", alias, True), ("alias_to_user", alias, True), ("alias_to_user", unknown, False)]
    assert str(user_id) not in str(audit) and "hozzáférési" not in str(audit)
    assert DataEncryption().decrypt(str(audit[0]["reason"])) == REASON[1]


def test_no_result_when_audit_cannot_be_sent(user_id, monkeypatch, capsys):
    monkeypatch.setattr(script.logger, "flush", lambda: False)
    assert script.main([user_alias(user_id), *REASON]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and str(user_id) not in captured.err


def test_reason_is_mandatory(user_id, audit, capsys):
    with pytest.raises(SystemExit):
        script.main([str(user_id)])
    assert script.main([str(user_id), "--reason", "  "]) == 1
    assert audit == [] and capsys.readouterr().out == ""
