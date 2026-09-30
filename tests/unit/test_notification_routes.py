"""A notification végpontok bekötése: útvonalak, szigorú kérés-séma, jogosultság-ellenőrzés és a config-validátor."""
import importlib

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

from core.config import config  # noqa: E402

PATHS = {
    "/v1/notification/preferences/get", "/v1/notification/preferences/set", "/v1/notification/preferences/reset",
    "/v1/notification/inbox/list", "/v1/notification/inbox/count", "/v1/notification/inbox/action",
    "/v1/notification/inbox/read", "/v1/notification/inbox/archive", "/v1/notification/inbox/delete",
}


@pytest.fixture(scope="module")
def client():
    """Csak a notification routerből épített mini alkalmazás: nincs adatbázis, migráció és `static` mappa."""
    from fastapi import FastAPI

    application = FastAPI()
    application.include_router(importlib.import_module("api.v1.notification_route").app)
    return TestClient(application, raise_server_exceptions=False)


def test_all_routes_are_registered(client):
    assert PATHS <= {route.path for route in client.app.routes}


@pytest.mark.parametrize("path, body", [
    ("/v1/notification/inbox/list", {"Bearer": "x", "user_id": "valaki-mas"}),
    ("/v1/notification/inbox/list", {"Bearer": "x", "load_number": 51}),
    ("/v1/notification/inbox/list", {"Bearer": "x", "filter": "minden"}),
    ("/v1/notification/inbox/action", {"Bearer": "x", "notification_id": "a", "action": "DELETE"}),
    ("/v1/notification/inbox/delete", {"Bearer": "x", "notification_ids": ["a"] * 101}),
    ("/v1/notification/inbox/delete", {"Bearer": "x", "notification_ids": []}),
    ("/v1/notification/preferences/set", {"Bearer": "x", "changes": [
        {"notification_type": "TaskDone", "channel": "SMS", "enabled": False}]}),
    ("/v1/notification/preferences/set", {"Bearer": "x", "changes": [
        {"notification_type": "TaskDone", "channel": "MAIL", "enabled": False, "user_id": "x"}]}),
    ("/v1/notification/preferences/set", {"Bearer": "x", "changes": []}),
])
def test_request_schema_is_strict(client, path, body):
    assert client.post(path, json=body).status_code == 422


def test_invalid_token_is_rejected_before_the_service(client, monkeypatch):
    route_module = importlib.import_module("api.v1.notification_route")
    monkeypatch.setattr(route_module, "ListInboxItems", lambda **_: pytest.fail("a service nem futhat"))

    response = client.post("/v1/notification/inbox/list", json={"Bearer": "nem-jwt"})

    assert response.status_code == 401


@pytest.mark.parametrize("key, data_key", [
    (b"", b"2" * 32),
    (b"1" * 16, b"2" * 32),
    (b"1" * 32, b"1" * 32),
])
def test_config_refuses_missing_short_or_shared_keys(monkeypatch, key, data_key):
    monkeypatch.setattr(config, "NOTIFICATION_KEY", key)
    monkeypatch.setattr(config, "NOTIFICATION_DATA_KEY", data_key)

    with pytest.raises(HTTPException):
        config._validate_notification_config()


def test_config_refuses_out_of_range_retention(monkeypatch):
    monkeypatch.setattr(config, "NOTIFICATION_INBOX_RETENTION_DAYS", 0)

    with pytest.raises(HTTPException):
        config._validate_notification_config()


def test_config_accepts_valid_notification_settings():
    config._validate_notification_config()
