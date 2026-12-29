"""Push tokenek: a végpontok be vannak kötve, és mindenki csak a saját eszközét kezelheti."""
import importlib
import uuid

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

from models import push_tokens_model  # noqa: E402
from notification_world import World  # noqa: E402
from services.notifiers.Push import PushDeactive, PushRegister  # noqa: E402

IP = "203.0.113.7"
TOKEN = "ExponentPushToken[abcdefghijklmnop]"


@pytest.fixture()
def world(monkeypatch):
    test_world = World()
    for name in ("register", "deactive"):
        module = importlib.import_module(f"services.notifiers.Push.{name}")
        monkeypatch.setattr(module, "SessionLocal", test_world.factory)
    return test_world


def _register(user_id: uuid.UUID, token: str = TOKEN, device_name: str = "Pixel") -> dict:
    return PushRegister(ip=IP, user_id=user_id, push_token=token, device_type="android", device_name=device_name)()


def _rows(world) -> list[tuple]:
    with world.factory() as session:
        return [(r.user_id, r.device_name, r.is_active) for r in session.query(push_tokens_model.PushTokens)]


def test_routes_are_mounted_in_the_real_app(app):
    assert {"/v1/mobil/register", "/v1/mobil/deactivate"} <= {getattr(route, "path", "") for route in app.routes}


@pytest.mark.parametrize("path, body", [
    ("/v1/mobil/register", {"token": TOKEN, "device_type": "android", "device_name": "Pixel"}),
    ("/v1/mobil/deactivate", {"token": TOKEN}),
])
def test_invalid_bearer_is_rejected(client, path, body):
    assert client.post(path, json={"Bearer": "nem-jwt", **body}).status_code == 401
    assert client.post(path, json=body).status_code == 422


def test_registering_again_updates_the_same_device(world):
    user_id = world.user("anna")
    _register(user_id)
    PushDeactive(ip=IP, user_id=user_id, push_token=TOKEN)()
    assert _rows(world) == [(user_id, "Pixel", False)]

    _register(user_id, device_name="Pixel 9")

    assert _rows(world) == [(user_id, "Pixel 9", True)]


def test_device_follows_the_user_who_logs_in_on_it(world):
    first, second = world.user("anna"), world.user("bela")
    _register(first)
    _register(second)
    assert _rows(world) == [(second, "Pixel", True)]


def test_other_users_token_cannot_be_deactivated(world):
    owner, other = world.user("anna"), world.user("bela")
    _register(owner)

    with pytest.raises(HTTPException) as foreign:
        PushDeactive(ip=IP, user_id=other, push_token=TOKEN)()
    with pytest.raises(HTTPException) as missing:
        PushDeactive(ip=IP, user_id=other, push_token="ExpoPushToken[nincs-ilyen-token]")()

    assert (foreign.value.status_code, foreign.value.detail) == (missing.value.status_code, missing.value.detail)
    assert _rows(world) == [(owner, "Pixel", True)]


@pytest.mark.parametrize("token", ["", "nem-expo-token-hanem-valami-mas", "ExpoPushToken[", "ExpoPushToken[abc]extra"])
def test_only_expo_tokens_are_accepted(world, token):
    with pytest.raises(HTTPException):
        _register(world.user("anna"), token=token)
    assert _rows(world) == []
