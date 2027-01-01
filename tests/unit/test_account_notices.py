"""Értesítés a fiók biztonsági változásairól és az e-mail-csere visszavonása (terv 7.1), sqlite."""
import datetime
import importlib
import pathlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
revert_model = importlib.import_module("models.auth.email_change_reverts_model")
backup_model = importlib.import_module("models.auth.totp_backup_codes_model")
modify = importlib.import_module("services.user.utils.modify.user")
notices = importlib.import_module("services.security.account_notices")
email_revert = importlib.import_module("services.security.email_revert")
context = importlib.import_module("services.audit.context")

OLD, NEW = "regi@example.com", "uj@example.com"


@pytest.fixture()
def world(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (user_model.User, revert_model.EmailChangeRevert, backup_model.TotpBackupCode):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    sent: list[tuple] = []
    for module in (modify, email_revert):
        monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setattr(core.config, "MAIL_ENABLED", True, raising=False)
    monkeypatch.setattr(notices, "_background", lambda ip, job: job())
    monkeypatch.setattr(notices, "send", lambda ip, user_id, text: sent.append(("notice", text)))
    monkeypatch.setattr(email_revert, "send_link",
                        lambda ip, user_id, old, token: sent.append(("link", old, token)))
    monkeypatch.setattr(email_revert, "revoke_user_sessions", lambda ip, user_id: sent.append(("revoked",)))
    with factory() as db:
        user = user_model.User(username="u", email=OLD, password="$argon2id$x", full_name="U")
        db.add(user)
        db.commit()
        user_id = user.id
    return factory, sent, user_id


def _user(factory, user_id):
    with factory() as db:
        return db.get(user_model.User, user_id)


def test_own_changes_send_notice_and_revert_link(world):
    _, sent, user_id = world
    modify.ModifyUser(ip="x", user_id=user_id, password="$argon2id$y")
    modify.ModifyUser(ip="x", user_id=user_id, is_2fa_enable=True)
    modify.ModifyUser(ip="x", user_id=user_id, email=NEW)
    assert sent[:2] == [("notice", notices.PASSWORD_CHANGED), ("notice", notices.MFA_CHANGED)]
    assert sent[2][:2] == ("link", OLD)


def test_admin_change_still_gives_the_old_address_a_link(world):
    _, sent, user_id = world
    token = context.begin("x")
    try:
        context.set_actor(uuid.uuid4())
        modify.ModifyUser(ip="x", user_id=user_id, email=NEW, password="$argon2id$y")
    finally:
        context.end(token)
    assert [item[0] for item in sent] == ["link"]


def test_revert_restores_the_address_and_locks_until_new_password(world):
    factory, sent, user_id = world
    modify.ModifyUser(ip="x", user_id=user_id, email=NEW)
    first = sent[-1][2]
    modify.ModifyUser(ip="x", user_id=user_id, email="harmadik@example.com")
    second = sent[-1][2]

    assert email_revert.revert("x", first) == OLD
    user = _user(factory, user_id)
    assert user.email == OLD and user.owner_confirmation_required_at is not None
    assert ("revoked",) in sent
    for used in (first, second):  # a későbbi csere linkje sem vihet vissza idegen címre
        with pytest.raises(email_revert.RevertError):
            email_revert.revert("x", used)


def test_old_address_cannot_be_taken_while_revertible(world):
    factory, _, user_id = world
    modify.ModifyUser(ip="x", user_id=user_id, email=NEW)
    with factory() as db:
        other = user_model.User(username="o", email="o@example.com", password="x", full_name="O")
        db.add(other)
        db.commit()
        other_id = other.id
    with pytest.raises(Exception) as error:
        modify.ModifyUser(ip="x", user_id=other_id, email=OLD)
    assert error.value.status_code in (400, 422)


def test_expired_link_is_rejected_and_purged(world, monkeypatch):
    factory, sent, user_id = world
    purge = importlib.import_module("services.security.purge")
    monkeypatch.setattr(purge, "SessionLocal", factory)
    modify.ModifyUser(ip="x", user_id=user_id, email=NEW)
    with factory() as db:
        db.query(revert_model.EmailChangeRevert).update(
            {revert_model.EmailChangeRevert.expires_at: datetime.datetime(2000, 1, 1)})
        db.commit()
    with pytest.raises(email_revert.RevertError):
        email_revert.check(sent[-1][2])
    with factory() as db:
        for selector, days in (("AAAA", 31), ("BBBB", 29), ("CCCC", None)):
            used = None if days is None else datetime.datetime.now() - datetime.timedelta(days=days)
            db.add(backup_model.TotpBackupCode(user_id=uuid.uuid4(), selector=selector, code_hash="x",
                                               used_at=used))
        db.commit()
    assert purge.purge_expired_credentials() == 2  # a link és a 31 napja felhasznált kód


def test_push_and_telegram_texts_carry_no_details():
    base = pathlib.Path(__file__).parents[2] / "app" / "conf" / "templates" / "notifiers"
    files = [base / "PUSH/AUTH" / f"{n}.json" for n in ("new_device", "login", "reset_password",
                                                       "admin_account_change")]
    files += [base / "TELEGRAM/AUTH" / n / f"{n}.json" for n in ("new_device", "login")]
    for path in files:
        text = path.read_text()
        assert "Biztonsági esemény történt a fiókodban" in text
        for detail in ("{{ip", "{{ ip", "{{fullname", "{{username", "{{device", "{{ device"):
            assert detail not in text, (path.name, detail)


@pytest.mark.parametrize("cimd_client", [False, True])
def test_new_application_is_announced_only_the_first_time(monkeypatch, cimd_client):
    authorize = importlib.import_module("services.oauth.authorize_service")
    tokens = importlib.import_module("models.auth.oauth_access_tokens_model").OAuthAccessToken
    engine = create_engine("sqlite://")
    tokens.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    sent: list[str] = []
    registered, user_id = uuid.uuid4(), uuid.uuid4()
    client_id = "https://app.example.com/client.json" if cimd_client else str(registered)
    monkeypatch.setattr(authorize, "SessionLocal", factory)
    monkeypatch.setattr(authorize.cimd, "is_cimd_client_id", lambda value: value.startswith("https://"))
    monkeypatch.setattr(authorize.client_validation, "load_client",
                        lambda value: type("C", (), {"db_id": registered})())
    monkeypatch.setattr(authorize.account_notices, "send", lambda ip, user, text: sent.append(text))

    authorize._notify_new_application("x", str(user_id), client_id)
    with factory() as db:
        db.add(tokens(user_id=user_id, name="t", token="t", expires_at=datetime.datetime(2030, 1, 1),
                      client_id=None if cimd_client else registered,
                      cimd_client_id=client_id if cimd_client else None))
        db.commit()
    authorize._notify_new_application("x", str(user_id), client_id)
    assert sent == [notices.NEW_APPLICATION]


def test_revert_page_renders_and_only_post_reverts(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    route = importlib.import_module("api.v1.oauth.account_route")
    from fastapi_limiter.depends import RateLimiter
    reverted: list[str] = []
    monkeypatch.setattr(route.account, "check_revert_token", lambda token: None)
    monkeypatch.setattr(route.account, "revert_email", lambda ip, token: reverted.append(token))
    monkeypatch.chdir(pathlib.Path(route.__file__).parents[3])  # a sablonmappa az app/-hoz relatív
    web = FastAPI()
    web.include_router(route.app)
    for item in route.app.routes:
        for dependency in item.dependant.dependencies:
            if isinstance(dependency.call, RateLimiter):
                web.dependency_overrides[dependency.call] = lambda: None
    client = TestClient(web)

    page = client.get("/oauth/revert-email", params={"token": 'abc"<x'})
    assert page.status_code == 200, page.text
    assert 'action="/oauth/revert-email"' in page.text
    assert "no-referrer" in page.text and 'abc"<x' not in page.text and reverted == []
    done = client.post("/oauth/revert-email", data={"token": "abc"})
    assert done.status_code == 200 and "Visszaállítva" in done.text and reverted == ["abc"]
