"""Eszközönkénti munkamenetek és 2FA tartalék kódok (sqlite)."""
import datetime
import importlib
import types
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
devices_model = importlib.import_module("models.auth.devices_model")
access_model = importlib.import_module("models.auth.oauth_access_tokens_model")
refresh_model = importlib.import_module("models.auth.oauth_refresh_tokens_model")
client_model = importlib.import_module("models.auth.oauthclient_model")
push_model = importlib.import_module("models.notification.push_tokens_model")
backup_model = importlib.import_module("models.auth.totp_backup_codes_model")
backup_codes = importlib.import_module("services.auth.MFA.backup_codes")
sessions = importlib.import_module("services.security.sessions")
purge = importlib.import_module("services.security.purge")
family = importlib.import_module("services.auth.token.refresh.family_revocation")

IP = "203.0.113.5"


def _now() -> datetime.datetime:
    return datetime.datetime.now(core.config.Timezone_OBJ)


@pytest.fixture()
def world(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (user_model.User, devices_model.Devices, client_model.OAuthClient, access_model.OAuthAccessToken,
                  refresh_model.OAuthRefreshToken, push_model.PushTokens, backup_model.TotpBackupCode):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (backup_codes, sessions, purge, family):
        monkeypatch.setattr(module, "SessionLocal", factory)
    audited: list[str] = []
    record = lambda *args, **kwargs: audited.append(next(a for a in args if hasattr(a, "code")).code)  # noqa: E731
    for module in (backup_codes, sessions):
        monkeypatch.setattr(module.audit, "record", record)
        monkeypatch.setattr(module.audit, "record_now", record)
    notices: list[int] = []
    monkeypatch.setattr(backup_codes, "_notify", lambda ip, user_id, left: notices.append(left))
    with factory() as db:
        user = user_model.User(username="anna", email="anna@example.com", password="x",
                               is_2fa_enable=True, totp_type=user_model.Totp_Type.TOTP, totp_secret="titok")
        db.add(user)
        db.commit()
        user_id = user.id
    return types.SimpleNamespace(factory=factory, user_id=user_id, audited=audited, notices=notices)


def _login(world, *, label: str | None, app: bool = False) -> types.SimpleNamespace:
    with world.factory() as db:
        device = None
        if not app:
            device = devices_model.Devices(name=uuid.uuid4().hex, type="android", label=label, safe_device=True,
                                           user_id=world.user_id, last_authentication=_now())
            db.add(device)
            db.flush()
            db.add(push_model.PushTokens(user_id=world.user_id, token=uuid.uuid4().hex, device_id=device.id))
        access = access_model.OAuthAccessToken(
            user_id=world.user_id, cimd_client_id="https://app.example/client.json", name="t",
            token=uuid.uuid4().hex, expires_at=_now() + datetime.timedelta(minutes=30),
            device_id=device.id if device else None, scopes=["task.read"] if app else None)
        db.add(access)
        db.flush()
        if not app:
            access.cimd_client_id, access.client_id = None, uuid.uuid4()
        family_id = uuid.uuid4()
        db.add(refresh_model.OAuthRefreshToken(
            id=uuid.uuid4().hex, user_id=world.user_id, access_token_id=access.id, family_id=family_id,
            expires_at=_now() + datetime.timedelta(days=30)))
        db.commit()
        return types.SimpleNamespace(session_id=family_id, access_id=access.id,
                                     device_id=device.id if device else None)


def _state(world, login) -> tuple[bool, bool, bool]:
    """(visszavont, megbízható eszköz, aktív push)"""
    with world.factory() as db:
        access = db.get(access_model.OAuthAccessToken, login.access_id)
        device = db.get(devices_model.Devices, login.device_id)
        push = db.query(push_model.PushTokens).filter(push_model.PushTokens.device_id == login.device_id).one()
        return access.revoked, device.safe_device, push.is_active


def test_sessions_are_listed_per_device_and_app_without_ip(world):
    phone = _login(world, label="Telefon")
    _login(world, label=None, app=True)
    listed = sessions._describe(sessions._active(world.user_id), phone.session_id)
    assert [(d["name"], d["platform"], d["current"]) for d in listed["devices"]] == [("Telefon", "android", True)]
    assert [a["name"] for a in listed["apps"]] == ["https://app.example/client.json"]
    assert not any("ip" in key for item in listed["devices"] + listed["apps"] for key in item)


def test_revoking_one_device_leaves_the_others(world):
    phone, laptop = _login(world, label="Telefon"), _login(world, label="Laptop")
    sessions._revoke_one(IP, world.user_id, world.user_id, phone.session_id, laptop.device_id)
    assert _state(world, phone) == (True, False, False)
    assert _state(world, laptop) == (False, True, True)
    assert world.audited == ["auth.session_revoked"]
    with world.factory() as db:  # a kiléptetett eszköz frissítése nem lopásgyanú
        ended = {row.access_token_id for row in db.query(refresh_model.OAuthRefreshToken)
                 if row.session_ended_at is not None}
    assert ended == {phone.access_id}
    assert [s.session_id for s in sessions._active(world.user_id)] == [laptop.session_id]


def test_a_session_of_someone_else_cannot_be_revoked(world):
    login = _login(world, label="Telefon")
    with pytest.raises(HTTPException) as error:
        sessions._revoke_one(IP, uuid.uuid4(), uuid.uuid4(), login.session_id, None)
    assert error.value.status_code == 404
    assert _state(world, login) == (False, True, True)


def test_forgetting_all_other_devices_keeps_the_current_one(world):
    phone, laptop = _login(world, label="Telefon"), _login(world, label="Laptop")
    sessions._forget_devices(world.user_id, laptop.device_id, None)
    assert _state(world, phone)[1:] == (False, False)
    assert _state(world, laptop)[1:] == (True, True)


def test_unused_sessions_and_devices_are_purged(world):
    old, fresh = _login(world, label="Regi"), _login(world, label="Uj")
    long_ago = _now() - datetime.timedelta(days=91)
    with world.factory() as db:
        db.get(access_model.OAuthAccessToken, old.access_id).expires_at = long_ago
        db.get(access_model.OAuthAccessToken, fresh.access_id).expires_at = long_ago  # a refresh még él
        db.query(refresh_model.OAuthRefreshToken).filter(
            refresh_model.OAuthRefreshToken.access_token_id == old.access_id).update({"expires_at": long_ago})
        db.get(devices_model.Devices, old.device_id).last_authentication = long_ago
        db.commit()
    assert purge.purge_expired_sessions() == 3
    with world.factory() as db:
        assert db.get(access_model.OAuthAccessToken, fresh.access_id) is not None
        assert db.get(devices_model.Devices, old.device_id) is None


def test_backup_code_works_once_in_any_spelling(world):
    codes = backup_codes.generate(world.user_id)
    assert len(set(codes)) == 10 and all(len(code) == 16 for code in codes)
    with world.factory() as db:
        assert not any(codes[0][5:10] in row.code_hash for row in db.query(backup_model.TotpBackupCode))
    assert backup_codes.consume(IP, world.user_id, f" {codes[0].lower().replace('-', ' ')} ")
    assert not backup_codes.consume(IP, world.user_id, codes[0])
    assert backup_codes.remaining(world.user_id) == 9
    assert world.notices == [9]
    assert world.audited == ["account.backup_codes_generated", "account.backup_code_used"]


def test_wrong_or_foreign_backup_code_is_rejected(world):
    code = backup_codes.generate(world.user_id)[0]
    wrong = code[:-1] + ("0" if code[-1] != "0" else "2")
    assert not backup_codes.consume(IP, world.user_id, wrong)
    assert not backup_codes.consume(IP, uuid.uuid4(), code)
    assert not backup_codes.consume(IP, world.user_id, "123456")
    assert backup_codes.remaining(world.user_id) == 10


def test_new_set_replaces_the_old_one(world):
    old = backup_codes.generate(world.user_id)[0]
    backup_codes.generate(world.user_id)
    assert not backup_codes.consume(IP, world.user_id, old)
    assert backup_codes.remaining(world.user_id) == 10


@pytest.mark.parametrize("change", [{"totp_secret": "masik"}, {"is_2fa_enable": False}])
def test_changing_2fa_drops_the_codes(world, change):
    backup_codes.generate(world.user_id)
    with world.factory() as db:
        user = db.get(user_model.User, world.user_id)
        user.full_name = "Anna"
        db.commit()
    assert backup_codes.remaining(world.user_id) == 10
    with world.factory() as db:
        user = db.get(user_model.User, world.user_id)
        for name, value in change.items():
            setattr(user, name, value)
        db.commit()
    assert backup_codes.remaining(world.user_id) == 0
