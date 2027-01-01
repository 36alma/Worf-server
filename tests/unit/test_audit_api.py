"""Az audit-admin API belépése és korlátai, adatbázis nélkül."""
import ipaddress
import time

import pyotp
import pytest
from fastapi.testclient import TestClient

from audit_jobs import admin, api, auth, crypto

PASSWORD = "hosszu-teszt-jelszo-123"
ORIGIN = "https://front.example.com"


@pytest.fixture()
def world(tmp_path, monkeypatch):
    line, uri = auth.new_admin("anna", PASSWORD)
    secret = pyotp.parse_uri(uri).secret
    admins_file = tmp_path / "admins"
    admins_file.write_text(line + "\n", encoding="utf-8")
    logins: list[tuple[str | None, bool]] = []
    monkeypatch.setattr(admin, "record_login", lambda db, name, ok: logins.append((name, ok)))
    settings = api.Settings(str(admins_file), (ipaddress.ip_network("10.0.0.0/8"),), (ORIGIN,),
                            crypto.generate_keys()["AUDIT_IP_PRIVATE_KEY"], "00" * 32)
    application = api.create_app(settings, None, None)  # type: ignore[arg-type]
    client = TestClient(application, client=("10.1.2.3", 5000))
    return {"client": client, "app": application, "secret": secret, "file": admins_file, "logins": logins}


def _code(world, offset: int = 0) -> str:
    return pyotp.TOTP(world["secret"]).at(int(time.time()) + offset)


def _login(world, **overrides):
    body = {"username": "anna", "password": PASSWORD, "totp": _code(world)} | overrides
    return world["client"].post("/auth/login", json=body)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_me_logout(world):
    response = _login(world)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    headers = _auth(response.json()["token"])
    assert world["client"].get("/auth/me", headers=headers).json() == {"username": "anna"}
    assert world["client"].post("/auth/logout", headers=headers).status_code == 204
    assert world["client"].get("/auth/me", headers=headers).status_code == 401
    assert world["logins"] == [("anna", True)]


@pytest.mark.parametrize("overrides", [
    {"password": "rossz-jelszo-rossz-jelszo"}, {"username": "bela"}, {"totp": "000000"}])
def test_wrong_credentials(world, overrides):
    if overrides.get("totp") == _code(world):
        overrides = {"totp": "111111"}
    assert _login(world, **overrides).status_code == 401
    assert world["logins"][-1][1] is False


def test_unknown_name_is_not_logged(world):
    _login(world, username="valaki@example.com")
    assert world["logins"] == [(None, False)]


def test_totp_code_works_once(world):
    code = _code(world)
    assert _login(world, totp=code).status_code == 200
    assert _login(world, totp=code).status_code == 401


def test_repeated_failures_block_even_the_right_password(world):
    for _ in range(5):
        assert _login(world, password="rossz-jelszo-rossz-jelszo").status_code == 401
    assert _login(world).status_code == 429


def test_removed_admin_loses_the_session(world):
    headers = _auth(_login(world).json()["token"])
    world["file"].write_text("", encoding="utf-8")
    assert world["client"].get("/auth/me", headers=headers).status_code == 401


def test_session_expires(world, monkeypatch):
    headers = _auth(_login(world).json()["token"])
    later = time.monotonic() + 31 * 60
    monkeypatch.setattr(auth.time, "monotonic", lambda: later)
    assert world["client"].get("/auth/me", headers=headers).status_code == 401


def test_other_network_gets_nothing(world):
    outside = TestClient(world["app"], client=("203.0.113.9", 5000))
    assert outside.post("/auth/login", json={}).status_code == 403
    assert outside.get("/meta").status_code == 403


def test_cors_allows_only_the_frontend(world):
    def preflight(origin: str):
        return world["client"].options("/events", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type"})

    assert preflight(ORIGIN).headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in preflight("https://evil.example.com").headers


@pytest.mark.parametrize("path", ["/meta", "/holds", "/restrictions", "/erasures"])
def test_data_needs_a_session(world, path):
    assert world["client"].get(path).status_code == 401
    assert world["client"].get(path, headers=_auth("kitalalt")).status_code == 401


def test_validation_error_does_not_echo_the_password(world):
    response = world["client"].post("/auth/login", json={"username": "anna", "password": PASSWORD, "totp": "x"})
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_search_needs_a_bounded_window_and_a_reason(world):
    headers = _auth(_login(world).json()["token"])
    for body in ({}, {"since": "2026-01-01T00:00:00Z", "until": "2026-02-01T00:00:00Z"},
                 {"since": "2020-01-01T00:00:00Z", "until": "2026-02-01T00:00:00Z", "reason": "incident"},
                 {"since": "2026-01-01T00:00:00", "until": "2026-02-01T00:00:00", "reason": "incident"}):
        assert world["client"].post("/events", json=body, headers=headers).status_code == 422
