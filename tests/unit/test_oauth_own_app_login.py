"""Saját alkalmazás OAuth belépése: eszközrögzítés, értesítés, hozzájárulás nélküli átirányítás."""
import datetime
import hashlib
import importlib
import types
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
devices_model = importlib.import_module("models.auth.devices_model")
device = importlib.import_module("services.oauth.device")
token_grant = importlib.import_module("services.oauth.token_grant")
route = importlib.import_module("api.v1.oauth.authorize_route")

OWN = "https://app.worf.example/client.json"
IP = "203.0.113.5"


@pytest.fixture()
def world(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (user_model.User, devices_model.Devices):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(device, "SessionLocal", factory)
    monkeypatch.setattr(core.config, "OAUTH_FIRST_PARTY_CLIENT_IDS", frozenset({OWN}))
    with factory() as db:
        user = user_model.User(username="anna", email="anna@example.com", password="x")
        db.add(user)
        db.commit()
        user_id = user.id
    issued: list[dict] = []
    notices: list[bool] = []
    monkeypatch.setattr(token_grant, "issue_token_pair",
                        lambda **kw: issued.append(kw) or {"access_token": "AT"})
    monkeypatch.setattr(device, "notify", lambda ip, uid, kind, new, token: notices.append(new))
    return types.SimpleNamespace(factory=factory, user_id=user_id, issued=issued, notices=notices)


def _login(world, **params) -> dict:
    client = types.SimpleNamespace(client_id=OWN)
    return token_grant._issue_to_own_app(IP, world.user_id, client, ["offline_access"], "aud", params)


def test_the_first_login_stores_the_device_and_returns_its_token(world):
    result = _login(world, device_type="android", device_name="Telefon", safe_device="true")
    with world.factory() as db:
        row = db.query(devices_model.Devices).one()
        assert (row.type, row.label, row.safe_device) == ("android", "Telefon", True)
        assert row.name == hashlib.sha256(result["device_token"].encode()).hexdigest()
        assert world.issued[0]["device_id"] == row.id
    assert world.notices == [True]


def test_the_known_device_is_not_reported_as_new(world):
    token = _login(world, device_type="android", safe_device="true")["device_token"]
    again = _login(world, device_type="android", device_token=token, device_name="Új név")
    assert "device_token" not in again
    with world.factory() as db:
        assert db.query(devices_model.Devices).one().label == "Új név"
    assert world.notices == [True, False]


def test_a_used_device_outlives_the_retention_period(world):
    _login(world, device_type="android", safe_device="true")
    long_ago = datetime.datetime(2000, 1, 1)
    with world.factory() as db:
        row = db.query(devices_model.Devices).one()
        row.last_authentication = long_ago
        db.commit()
        device_id = row.id
    device.touch(device_id)
    device.touch(None)
    with world.factory() as db:
        assert db.query(devices_model.Devices).one().last_authentication.year > long_ago.year


def test_an_untrusted_device_gets_no_token(world):
    assert "device_token" not in _login(world, device_type="web")


def test_a_device_token_of_someone_else_is_not_accepted(world):
    token = _login(world, device_type="web", safe_device="true")["device_token"]
    info = device.DeviceInfo(type="web", name=None, token=token, safe=False)
    assert device.register(uuid.uuid4(), info).new is True


@pytest.mark.parametrize("client_id, consent_page", [(OWN, False), ("https://other.example/c.json", True)])
def test_only_foreign_apps_see_the_consent_page(world, monkeypatch, client_id, consent_page):
    calls: list[str] = []
    monkeypatch.setattr(route, "_handle_consent", lambda request, rid, action: calls.append(action))
    monkeypatch.setattr(route, "_render", lambda request, ip, filename, ctx: calls.append(filename))
    route._after_login(None, IP, "rid", {"client_id": client_id, "scope": []})
    assert calls == (["consent.html"] if consent_page else ["approve"])


def test_both_notices_are_sent_for_a_new_device(world, monkeypatch):
    sent: list[str] = []

    class _Notifiers:
        def __init__(self, *, message_obj, **kwargs):
            self.kind = message_obj.Type

        async def __call__(self):
            sent.append(self.kind)

    monkeypatch.setattr(device, "Notifiers", _Notifiers)
    device._send(IP, world.user_id, "web", True, "AT")
    device._send(IP, world.user_id, "web", False, "AT")
    assert sent == ["NewDevice", "LoginNotifier", "LoginNotifier"]
