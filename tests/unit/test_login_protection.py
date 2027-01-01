"""Belépésvédelem: zárolás, IP-tiltás és az admin műveletek (sqlite + memóriás Redis-helyettesítő)."""
import datetime
import hashlib
import importlib
import time
import types
import uuid

import pyotp
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
locked_model = importlib.import_module("models.security.locked_users_model")
banned_model = importlib.import_module("models.security.banned_ip_model")
devices_model = importlib.import_module("models.auth.devices_model")
backup_model = importlib.import_module("models.auth.totp_backup_codes_model")
protection = importlib.import_module("services.security.protection")
ip_ban = importlib.import_module("services.security.ip_ban")
security_admin = importlib.import_module("services.security.admin")
purge = importlib.import_module("services.security.purge")
middleware = importlib.import_module("services.security.middleware")

IP, OTHER_IP, EMAIL = "203.0.113.5", "198.51.100.9", "anna@example.com"


class FakeRedis:
    """Csak a védelem által használt műveletek, lejárattal."""

    def __init__(self) -> None:
        self.data: dict[str, object] = {}
        self.expiry: dict[str, float] = {}
        self.now = time.time()

    def _live(self, key):
        if key in self.expiry and self.expiry[key] <= self.now:
            self.data.pop(key, None)
            self.expiry.pop(key)
        return self.data.get(key)

    def get(self, key):
        return self._live(key)

    def set(self, key, value, ex=None, nx=False):
        if nx and self._live(key) is not None:
            return None
        self.data[key] = value
        if ex:
            self.expiry[key] = self.now + ex
        return True

    def exists(self, key):
        return int(self._live(key) is not None)

    def incr(self, key):
        self.data[key] = int(self._live(key) or 0) + 1
        return self.data[key]

    def expire(self, key, seconds):
        self.expiry[key] = self.now + seconds

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)
            self.expiry.pop(key, None)

    def sadd(self, key, value):
        members = self._live(key) or set()
        members.add(value)
        self.data[key] = members

    def scard(self, key):
        return len(self._live(key) or ())


@pytest.fixture()
def world(monkeypatch):
    # a middleware szálkészletben kérdez le: minden szál ugyanazt a memóriás adatbázist lássa
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (user_model.User, locked_model.LockedUsers, banned_model.BannedIP, devices_model.Devices,
                  backup_model.TotpBackupCode):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (protection, ip_ban, security_admin, purge):
        monkeypatch.setattr(module, "SessionLocal", factory)
    fake = FakeRedis()
    monkeypatch.setattr(protection, "client", lambda: fake)
    monkeypatch.setattr(core.config, "BAN_HMAC_KEY", "11" * 32)
    monkeypatch.setattr(core.config, "LOGIN_BAN_ACCOUNT_THRESHOLD", 3)
    with factory() as session:
        user = user_model.User(username="anna", email=EMAIL, password="x")
        session.add(user)
        session.commit()
        user_id = user.id
    return types.SimpleNamespace(factory=factory, redis=fake, user_id=user_id)


def _fail(times: int, ip: str = IP, email: str = EMAIL) -> list[int]:
    return [protection.register_failure(ip, email) for _ in range(times)]


def test_five_failures_lock_that_account_and_ip_only(world):
    assert _fail(5) == [0, 0, 0, 0, 15 * 60]
    assert protection.is_locked(IP, EMAIL, world.user_id)
    assert not protection.is_locked(OTHER_IP, EMAIL, world.user_id)
    assert not protection.is_locked(IP, "bela@example.com", None)
    world.redis.now += 15 * 60 + 1
    assert not protection.is_locked(IP, EMAIL, world.user_id)


def test_repeated_locks_double(world):
    assert _fail(5)[-1] == 15 * 60
    world.redis.now += 15 * 60 + 1
    assert _fail(5)[-1] == 30 * 60


def test_unknown_email_is_locked_the_same_way(world):
    _fail(5, email="senki@example.com")
    assert protection.is_locked(IP, "SENKI@example.com ", None)
    assert not any("senki" in key for key in world.redis.data)


def test_success_clears_the_pair_counter(world):
    _fail(4)
    protection.register_success(IP, EMAIL)
    assert _fail(4) == [0, 0, 0, 0]


def test_distributed_guessing_slows_the_account_but_not_the_trusted_device(world):
    for index in range(10):
        _fail(1, ip=f"192.0.2.{index + 1}")
    assert protection.is_locked(OTHER_IP, EMAIL, world.user_id)
    token = str(uuid.uuid4())
    with world.factory() as session:
        session.add(devices_model.Devices(
            name=hashlib.sha256(token.encode()).hexdigest(), type="web", safe_device=True,
            user_id=world.user_id, last_authentication=datetime.datetime.now(core.config.Timezone_OBJ)))
        session.commit()
    assert not protection.is_locked(OTHER_IP, EMAIL, world.user_id, token)
    assert protection.is_locked(OTHER_IP, EMAIL, world.user_id, "kitalalt")
    world.redis.now += 31
    assert not protection.is_locked(OTHER_IP, EMAIL, world.user_id)


def test_reset_lifts_automatic_but_not_admin_locks(world):
    _fail(5)
    protection.reset(EMAIL)
    assert not protection.is_locked(IP, EMAIL, world.user_id)
    with world.factory() as session:
        session.add(locked_model.LockedUsers(user_id=world.user_id, reason="abuse"))
        session.commit()
    protection.reset(EMAIL)
    assert protection.is_locked(IP, EMAIL, world.user_id)


def _banned_app() -> TestClient:
    application = FastAPI()

    @application.post("/v1/auth/login")
    def login():
        return {}

    @application.get("/v1/other")
    def other():
        return {}

    application.add_middleware(middleware.IpBanMiddleware)
    return TestClient(application, client=(IP, 4000))


def test_many_accounts_from_one_ip_ban_only_the_login(world):
    for name in ("a", "b", "c"):
        ip_ban.register_failed_account(IP, f"{name}@example.com")
    client = _banned_app()
    response = client.post("/v1/auth/login")
    assert response.status_code == 403
    assert core.config.SUPPORT_MAIL in response.json()["detail"]
    assert client.get("/v1/other").status_code == 200
    with world.factory() as session:
        row = session.query(banned_model.BannedIP).one()
        assert row.scope == "login" and row.banned_by is None and IP.encode() not in row.ip_hmac


def test_manual_ban_blocks_everything_and_can_be_lifted(world, monkeypatch):
    actor = uuid.uuid4()
    monkeypatch.setattr(security_admin, "require_fresh_totp", lambda *args: None)
    ban_id = security_admin.ban_ip(OTHER_IP, actor, IP, "abuse", 1, "000000")
    client = _banned_app()
    assert client.get("/v1/other").status_code == 403
    assert [ban["ban_id"] for ban in security_admin.list_bans(10, 0)] == [ban_id]
    assert security_admin.unban_ip(OTHER_IP, actor, None, IP, "000000") == 1
    assert client.get("/v1/other").status_code == 200


def test_allowlisted_and_own_addresses_cannot_be_banned(world, monkeypatch):
    monkeypatch.setattr(security_admin, "require_fresh_totp", lambda *args: None)
    monkeypatch.setenv("IP_BAN_ALLOWLIST", "203.0.113.0/24")
    for address in (IP, "127.0.0.1"):
        with pytest.raises(HTTPException):
            security_admin.ban_ip(OTHER_IP, uuid.uuid4(), address, "abuse", 1, "000000")
    with pytest.raises(HTTPException) as own:
        security_admin.ban_ip(OTHER_IP, uuid.uuid4(), OTHER_IP, "abuse", 1, "000000")
    assert own.value.status_code == 403


def test_lookup_failure_closes_the_login_only(world, monkeypatch):
    def broken(ip):
        raise RuntimeError("nincs adatbázis")

    monkeypatch.setattr(ip_ban, "ban_scope", broken)
    client = _banned_app()
    assert client.post("/v1/auth/login").status_code == 503
    assert client.get("/v1/other").status_code == 200


def test_fresh_totp_is_required_and_single_use(world, monkeypatch):
    secret = pyotp.random_base32()
    monkeypatch.setattr(security_admin, "check_mfa_attempt", lambda ip, user_id: None)
    monkeypatch.setattr(security_admin, "TOTP_Cover", lambda: types.SimpleNamespace(decode=lambda value: value))
    with pytest.raises(HTTPException):  # nincs 2FA a fiókon
        security_admin.require_fresh_totp(IP, world.user_id, "123456")
    with world.factory() as session:
        user = session.get(user_model.User, world.user_id)
        user.is_2fa_enable, user.totp_type, user.totp_secret = True, user_model.Totp_Type.TOTP, secret
        session.commit()
    code = pyotp.TOTP(secret).now()
    security_admin.require_fresh_totp(IP, world.user_id, code)
    with pytest.raises(HTTPException):
        security_admin.require_fresh_totp(IP, world.user_id, code)


def test_lock_mail_is_sent_at_most_hourly(world):
    assert protection.claim_notification(world.user_id)
    assert not protection.claim_notification(world.user_id)
    world.redis.now += 60 * 60 + 1
    assert protection.claim_notification(world.user_id)


def test_old_records_are_purged(world):
    old = datetime.datetime.now(core.config.Timezone_OBJ) - datetime.timedelta(days=31)
    with world.factory() as session:
        session.add(locked_model.LockedUsers(user_id=world.user_id, reason="abuse", lifted_at=old))
        session.add(locked_model.LockedUsers(user_id=world.user_id, reason="abuse"))
        session.add(banned_model.BannedIP(ip_hmac=b"x" * 32, reason="abuse", expires_at=old))
        session.commit()
    assert purge.purge_expired_protection_records() == 2
