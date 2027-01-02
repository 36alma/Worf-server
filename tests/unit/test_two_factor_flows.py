"""Kétlépcsős bejelentkezés: natív API és OAuth webes flow (sqlite, a modellek valódi tábláival).

Regressziók: az emailes 2FA kimaradt (a jelszó egyedül elég volt), a natív API a helyes TOTP és emailes
kódot is elutasította.
"""
import importlib
import types
from pathlib import Path

import pyotp
import pytest
import uuid6
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
twofa_model = importlib.import_module("models.auth.twofa_tokens_model")
code_model = importlib.import_module("models.auth.multifactorauthentication_email_code_model")
locked_users_model = importlib.import_module("models.security.locked_users_model")
login_mod = importlib.import_module("services.auth.login.login")
mfa_mod = importlib.import_module("services.auth.MFA.main")
totp_mod = importlib.import_module("services.auth.MFA.totp")
email_code = importlib.import_module("services.auth.MFA.utils.email_code")
authenticate = importlib.import_module("services.oauth.authenticate")
protection = importlib.import_module("services.security.protection")
cover = importlib.import_module("services.auth.MFA.utils.totp_cover").TOTP_Cover()
schemas = importlib.import_module("schemas.IN")

PASSWORD = "Correct-Horse-Battery-1!"
CLIENT = {"client_id": str(uuid6.uuid7()), "client_secret": str(uuid6.uuid7()), "device_type": "web"}
IP = "203.0.113.5"


def _restore_tz(obj, _context):
    # sqlite eldobja a tzinfo-t; a PostgreSQL timezone-aware értéket ad vissza.
    if obj.expires_at is not None and obj.expires_at.tzinfo is None:
        set_committed_value(obj, "expires_at", core.config.Timezone_OBJ.localize(obj.expires_at))


@pytest.fixture()
def env(monkeypatch):
    # egy közös kapcsolat: a TestClient külön szálon futtatja a végpontokat
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (user_model.User, twofa_model.TwofaTokens, code_model.MultifactorAuthenticationEmailCode,
                  locked_users_model.LockedUsers):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (login_mod, mfa_mod, totp_mod, email_code, authenticate, protection):
        monkeypatch.setattr(module, "SessionLocal", factory)

    class _Login:
        def __init__(self, **kwargs):
            pass

        def __call__(self):
            return "LOGGED_IN"

    monkeypatch.setattr(login_mod, "LoginHandel", _Login)
    monkeypatch.setattr(mfa_mod, "LoginHandel", _Login)

    mailed: list[str] = []

    class _Mail:
        def __init__(self, ip, types, message_obj):
            self.message = message_obj

        async def __call__(self):
            mailed.append(self.message.email_code)

    monkeypatch.setattr(email_code, "Notifiers", _Mail)
    monkeypatch.setattr(email_code, "EmailMFA", lambda **kw: types.SimpleNamespace(**kw))

    for model in (twofa_model.TwofaTokens, code_model.MultifactorAuthenticationEmailCode):
        event.listen(model, "load", _restore_tz)

    secret = pyotp.random_base32()
    password_hash = core.passwordmanger.Hasher(PASSWORD)

    def add_user(method):
        name = f"u{uuid6.uuid7().hex}"
        with factory() as session:
            user = user_model.User(
                username=name, email=f"{name}@example.com", password=password_hash, is_2fa_enable=True,
                totp_type=method, totp_secret=cover.encode(secret) if method == user_model.Totp_Type.TOTP else None)
            session.add(user)
            session.commit()
            return types.SimpleNamespace(id=user.id, email=user.email)

    yield types.SimpleNamespace(add_user=add_user, secret=secret, mailed=mailed)
    for model in (twofa_model.TwofaTokens, code_model.MultifactorAuthenticationEmailCode):
        event.remove(model, "load", _restore_tz)


def _login(email, password=PASSWORD):
    return login_mod.Auth_Login(ip=IP, user=schemas.UserLogin(email=email, password=password, **CLIENT))()


def _mfa_token(email):
    response = _login(email)
    assert response.status_code == 303
    return response.headers["location"].split("multi_factor_token=")[1].split("&")[0]


def _second_step(token, method, **extra):
    payload = schemas.UserMultiFactorAuthentication(
        multi_factor_token=token, multi_factor_type=method, **CLIENT, **extra)
    return mfa_mod.MultiFactorAuthentication_Class(ip=IP, user=payload)()


def _wrong(code):
    return "000000" if code != "000000" else "111111"


def test_totp_correct_code_logs_in_and_token_is_single_use(env):
    token = _mfa_token(env.add_user(user_model.Totp_Type.TOTP).email)
    code = pyotp.TOTP(env.secret).now()
    assert _second_step(token, "totp", totp_number=code) == "LOGGED_IN"
    with pytest.raises(HTTPException) as exc:
        _second_step(token, "totp", totp_number=code)
    assert exc.value.status_code == 401


def test_email_user_needs_the_mailed_code(env):
    user = env.add_user(user_model.Totp_Type.EMAIL)
    token = _mfa_token(user.email)  # jelszóval egyedül nem lehet belépni
    assert _second_step(token, "email") == {"message": "Email kód küldve."}
    code = env.mailed[-1]
    with pytest.raises(HTTPException):
        _second_step(token, "email", email_code=_wrong(code))
    assert _second_step(token, "email", email_code=code) == "LOGGED_IN"
    assert email_code.consume(user.id, code) is False


def test_resend_invalidates_the_previous_code(env):
    user = env.add_user(user_model.Totp_Type.EMAIL)
    email_code.issue_and_send(IP, user.id)
    email_code.issue_and_send(IP, user.id)
    old, new = env.mailed[-2:]
    if old != new:
        assert email_code.consume(user.id, old) is False
    assert email_code.consume(user.id, new) is True


def test_totp_account_cannot_be_downgraded_to_email(env):
    token = _mfa_token(env.add_user(user_model.Totp_Type.TOTP).email)
    with pytest.raises(HTTPException) as exc:
        _second_step(token, "email")
    assert exc.value.status_code == 409
    assert env.mailed == []


def test_code_guessing_is_limited_per_user(env):
    token = _mfa_token(env.add_user(user_model.Totp_Type.TOTP).email)
    wrong = _wrong(pyotp.TOTP(env.secret).now())
    statuses = []
    for _ in range(11):
        with pytest.raises(HTTPException) as exc:
            _second_step(token, "totp", totp_number=wrong)
        statuses.append(exc.value.status_code)
    assert statuses == [401] * 10 + [429]


def test_web_flow_requires_email_code(env):
    user = env.add_user(user_model.Totp_Type.EMAIL)
    result = authenticate.authenticate_credentials(IP, user.email, PASSWORD)
    assert result is not None and result.mfa_required and result.mfa_type == "email"
    authenticate.send_email_factor(IP, user.id)
    code = env.mailed[-1]
    assert authenticate.verify_second_factor(IP, user.id, _wrong(code)) is False
    assert authenticate.verify_second_factor(IP, user.id, code) is True
    assert authenticate.verify_second_factor(IP, user.id, code) is False


def test_unknown_email_and_wrong_password_look_the_same(env):
    user = env.add_user(user_model.Totp_Type.TOTP)
    errors = []
    for email in (user.email, "nobody@example.com"):
        with pytest.raises(HTTPException) as exc:
            _login(email, password="not-the-password")
        errors.append((exc.value.status_code, exc.value.detail))
    assert errors[0] == errors[1]


@pytest.fixture()
def web(env, monkeypatch):
    """A szerver renderelte OAuth lépések valódi végpontokon, memóriabeli Redis helyett."""
    route = importlib.import_module("api.v1.oauth.authorize_route")
    service = importlib.import_module("services.oauth.authorize_service")
    pending = {"rid": {"status": "pending_login", "client_name": "App", "scope": ["a", "b"]}}
    granted: dict[str, set[str]] = {}
    logins: list[str] = []
    monkeypatch.setattr(service.store, "get_authorization_request",
                        lambda rid: dict(pending[rid]) if rid in pending else None)
    monkeypatch.setattr(service.store, "update_authorization_request", pending.__setitem__)
    monkeypatch.setattr(service, "_user_granted_scopes", lambda ip, uid: granted.get(str(uid), {"a", "b"}))
    monkeypatch.setattr(authenticate.audit, "record_now",
                        lambda action, **kw: logins.append(action.name))
    monkeypatch.chdir(Path(__file__).resolve().parents[2] / "app")
    app = FastAPI()
    app.include_router(route.app)
    client = TestClient(app)

    def post(step, **data):
        return client.post(f"/oauth/authorize/{step}", data={"request_id": "rid", **data})

    return types.SimpleNamespace(post=post, pending=pending, granted=granted, audited=logins)


def test_web_email_code_can_be_resent(env, web):
    user = env.add_user(user_model.Totp_Type.EMAIL)
    assert "Új kód küldése" in web.post("authenticate", email=user.email, password=PASSWORD).text
    first = env.mailed[-1]
    assert "Új kódot küldtünk" in web.post("resend-mfa").text
    assert len(env.mailed) == 2
    if first != env.mailed[-1]:
        assert "Érvénytelen kód" in web.post("verify-mfa", totp_number=first).text
    web.post("verify-mfa", totp_number=env.mailed[-1])
    assert web.pending["rid"]["status"] == "pending_consent"
    assert web.audited == ["AUTH_MFA", "AUTH_LOGIN"]


def test_web_totp_page_has_no_resend(env, web):
    user = env.add_user(user_model.Totp_Type.TOTP)
    page = web.post("authenticate", email=user.email, password=PASSWORD).text
    assert "Vissza a bejelentkezéshez" in page and "Új kód küldése" not in page
    web.post("resend-mfa")
    assert env.mailed == [] and web.pending["rid"]["status"] == "pending_mfa"
    web.post("verify-mfa", totp_number=pyotp.TOTP(env.secret).now())
    assert web.pending["rid"]["status"] == "pending_consent"


def test_web_back_to_login_forgets_the_account_and_its_scopes(env, web):
    narrow = env.add_user(user_model.Totp_Type.TOTP)
    web.granted[str(narrow.id)] = {"a"}
    web.post("authenticate", email=narrow.email, password=PASSWORD)
    assert web.pending["rid"]["scope"] == ["a"]
    web.post("page", page="login")
    assert web.pending["rid"]["status"] == "pending_login"
    assert "user_id" not in web.pending["rid"] and web.pending["rid"]["scope"] == ["a", "b"]
    # a régi kód a visszalépés után nem léptet tovább
    web.post("verify-mfa", totp_number=pyotp.TOTP(env.secret).now())
    assert web.pending["rid"]["status"] == "pending_login"
    wide = env.add_user(user_model.Totp_Type.TOTP)
    web.post("authenticate", email=wide.email, password=PASSWORD)
    assert web.pending["rid"]["scope"] == ["a", "b"]
