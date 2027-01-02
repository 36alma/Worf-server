"""Saját OAuth kliens jogai és a token visszavonás (RFC 7009), sqlite-on."""
import datetime
import hashlib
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
sessions = importlib.import_module("services.security.sessions")
revocation = importlib.import_module("services.oauth.revocation")
family = importlib.import_module("services.auth.token.refresh.family_revocation")

IP = "203.0.113.5"
OWN_URL = "https://app.worf.example/client.json"
OTHER_URL = "https://other.example/client.json"


def _now() -> datetime.datetime:
    return datetime.datetime.now(core.config.Timezone_OBJ)


@pytest.fixture()
def world(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (user_model.User, devices_model.Devices, client_model.OAuthClient, access_model.OAuthAccessToken,
                  refresh_model.OAuthRefreshToken):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (sessions, revocation, family):
        monkeypatch.setattr(module, "SessionLocal", factory)
    audited: list[str] = []
    monkeypatch.setattr(revocation.audit, "record_done", lambda action, **kwargs: audited.append(action.code))
    monkeypatch.setattr(core.config, "OAUTH_FIRST_PARTY_CLIENT_IDS", frozenset({OWN_URL}))
    with factory() as db:
        user = user_model.User(username="anna", email="anna@example.com", password="x")
        db.add(user)
        db.commit()
        user_id = user.id
    clients = {url: types.SimpleNamespace(client_id=url, db_id=uuid.uuid5(uuid.NAMESPACE_URL, url))
               for url in (OWN_URL, OTHER_URL)}
    monkeypatch.setattr(revocation, "load_and_auth_client", lambda params: clients[params["client_id"]])
    return types.SimpleNamespace(factory=factory, user_id=user_id, audited=audited, clients=clients)


def _login(world, url: str) -> types.SimpleNamespace:
    jti, refresh_token = uuid.uuid4().hex, uuid.uuid4().hex
    with world.factory() as db:
        access = access_model.OAuthAccessToken(
            user_id=world.user_id, cimd_client_id=url, name="t", token=jti, scopes=["offline_access"],
            expires_at=_now() + datetime.timedelta(minutes=15))
        db.add(access)
        db.flush()
        family_id = uuid.uuid4()
        db.add(refresh_model.OAuthRefreshToken(
            id=hashlib.sha512(refresh_token.encode()).hexdigest(), user_id=world.user_id,
            access_token_id=access.id, family_id=family_id, client_id=world.clients[url].db_id,
            expires_at=_now() + datetime.timedelta(days=30)))
        db.commit()
        return types.SimpleNamespace(jti=jti, refresh_token=refresh_token, access_id=access.id,
                                     session_id=family_id)


def _revoked(world, login) -> bool:
    with world.factory() as db:
        return db.get(access_model.OAuthAccessToken, login.access_id).revoked


def _as_bearer(monkeypatch, world, login) -> None:
    monkeypatch.setattr(sessions, "AccessTokenUserID", lambda **kwargs: world.user_id)
    monkeypatch.setattr(sessions.jwttokendecoded, "JWTTokenDecoded", lambda **kwargs: {"jti": login.jti})


def test_the_own_client_may_manage_sessions(world, monkeypatch):
    mine = _login(world, OWN_URL)
    _login(world, OTHER_URL)
    _as_bearer(monkeypatch, world, mine)
    listed = sessions.list_own(IP, "token")
    assert [(d["name"], d["current"]) for d in listed["devices"]] == [(OWN_URL, True)]
    assert [a["name"] for a in listed["apps"]] == [OTHER_URL]


def test_another_client_may_not(world, monkeypatch):
    _as_bearer(monkeypatch, world, _login(world, OTHER_URL))
    with pytest.raises(HTTPException) as error:
        sessions.list_own(IP, "token")
    assert error.value.status_code == 403


@pytest.mark.parametrize("kind", ["refresh_token", "access_token"])
def test_revoking_either_token_ends_the_whole_session(world, monkeypatch, kind):
    login, other = _login(world, OWN_URL), _login(world, OTHER_URL)
    monkeypatch.setattr(revocation.jwttokendecoded, "JWTTokenDecoded",
                        lambda ip, token, verify_exp: {"jti": login.jti} if token == "jwt" else False)
    token = login.refresh_token if kind == "refresh_token" else "jwt"
    revocation.revoke_token(IP, {"token": token, "client_id": OWN_URL})
    revocation.revoke_token(IP, {"token": token, "client_id": OWN_URL})  # ismételve sem hiba
    assert _revoked(world, login) and not _revoked(world, other)
    assert [s.session_id for s in sessions._active(world.user_id)] == [other.session_id]
    assert world.audited == ["auth.logout"]
    with world.factory() as db:  # a lezárt munkamenet frissítése nem lopásgyanú
        assert db.get(refresh_model.OAuthRefreshToken,
                      hashlib.sha512(login.refresh_token.encode()).hexdigest()).session_ended_at is not None


def test_a_client_cannot_revoke_the_token_of_another(world, monkeypatch):
    login = _login(world, OWN_URL)
    monkeypatch.setattr(revocation.jwttokendecoded, "JWTTokenDecoded",
                        lambda ip, token, verify_exp: {"jti": login.jti} if token == "jwt" else False)
    for token in (login.refresh_token, "jwt", "ismeretlen"):
        revocation.revoke_token(IP, {"token": token, "client_id": OTHER_URL})
    assert not _revoked(world, login) and world.audited == []


def test_the_client_id_list_is_validated():
    config_module = importlib.import_module("core.config")
    value = uuid.uuid4()
    parsed = config_module._parse_client_ids(f" {str(value).upper()}, {OWN_URL} ,")
    assert parsed == {str(value), OWN_URL}
    with pytest.raises(Exception):
        config_module._parse_client_ids("frontend")
