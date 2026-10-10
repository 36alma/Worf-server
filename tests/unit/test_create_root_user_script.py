"""A `scripts/create_root_user.py` CLI tesztjei in-memory sqlite adatbázison."""
import io

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

import utils.usernamecreate as usernamecreate  # noqa: E402
from core import passwordmanger  # noqa: E402
from db.base import Base  # noqa: E402
from models import role_model, user_model  # noqa: E402
from scripts import create_root_user as script  # noqa: E402
from services.user.utils.create import user as create_user_module  # noqa: E402

EMAIL = "root@example.com"
FULL_NAME = "Kovács Anna"
PASSWORD = "Er0s-Jelszo!"


@pytest.fixture
def factory(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[role_model.Role.__table__, user_model.User.__table__])
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    for module in (script, create_user_module, usernamecreate):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(script.logger, "auth", lambda *args, **kwargs: None)
    with session_factory() as session:
        session.add(role_model.Role(name="root"))
        session.commit()
    yield session_factory
    engine.dispose()


def _users(factory) -> list[user_model.User]:
    with factory() as session:
        users = session.query(user_model.User).all()
        for user in users:
            _ = user.role.name if user.role else None
        return users


def test_creates_verified_active_root_user(factory) -> None:
    result = script.create_root_user(email=EMAIL, full_name=FULL_NAME, password=PASSWORD)

    [user] = _users(factory)
    assert str(user.id) == result["user_id"]
    assert user.role is not None and user.role.name == "root"
    assert user.is_active and user.email_verified
    assert user.password != PASSWORD
    assert passwordmanger.Check(user.password, PASSWORD)


@pytest.mark.parametrize(
    ("email", "full_name", "password", "message"),
    [
        ("nem-email", FULL_NAME, PASSWORD, "Érvénytelen email"),
        (EMAIL, "anna", PASSWORD, "Érvénytelen teljes név"),
        (EMAIL, FULL_NAME, "gyenge", "jelszószabályzatnak"),
    ],
)
def test_rejects_invalid_input(factory, email: str, full_name: str, password: str, message: str) -> None:
    with pytest.raises(script.CliError, match=message):
        script.create_root_user(email=email, full_name=full_name, password=password)
    assert _users(factory) == []


def test_rejects_existing_email(factory) -> None:
    script.create_root_user(email=EMAIL, full_name=FULL_NAME, password=PASSWORD)
    with pytest.raises(script.CliError, match="már létezik"):
        script.create_root_user(email=EMAIL, full_name="Nagy Béla", password=PASSWORD)
    assert len(_users(factory)) == 1


def test_missing_role_is_reported(factory) -> None:
    with pytest.raises(script.CliError, match="'superuser' szerepkör nem létezik"):
        script.create_root_user(email=EMAIL, full_name=FULL_NAME, password=PASSWORD, role_name="superuser")


def test_main_reads_password_from_stdin(factory, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))

    code = script.main(["--email", EMAIL, "--full-name", FULL_NAME, "--password-stdin"])

    assert code == 0
    assert "Felhasználó létrehozva" in capsys.readouterr().out
    assert len(_users(factory)) == 1


def test_main_prompts_twice_and_rejects_mismatch(factory, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    answers = iter([PASSWORD, PASSWORD + "x"])
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt="": next(answers))

    code = script.main(["--email", EMAIL, "--full-name", FULL_NAME])

    assert code == 1
    assert "nem egyezik" in capsys.readouterr().err
    assert _users(factory) == []
