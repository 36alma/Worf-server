"""A saját 2FA, jelszó és e-mail-cím módosítása: jelszó, a mostani faktor kódja és az új faktor igazolása."""
import importlib
import re
import types
from pathlib import Path

import pyotp
import pytest
import uuid6
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
code_model = importlib.import_module("models.auth.multifactorauthentication_email_code_model")
backup_model = importlib.import_module("models.auth.totp_backup_codes_model")
self_service = importlib.import_module("services.auth.MFA.self_service")
backup_codes = importlib.import_module("services.auth.MFA.backup_codes")
email_code = importlib.import_module("services.auth.MFA.utils.email_code")
limits = importlib.import_module("services.auth.MFA.utils.limits")
sessions = importlib.import_module("services.security.sessions")
security_admin = importlib.import_module("services.security.admin")
modify = importlib.import_module("services.user.utils.modify.user")
user_service = importlib.import_module("services.user.user")
schemas = importlib.import_module("schemas.IN")
cover = importlib.import_module("services.auth.MFA.utils.totp_cover").TOTP_Cover()

Type = user_model.Totp_Type
PASSWORD = "Correct-Horse-Battery-1!"
NEW_PASSWORD = "Another-Strong-Passphrase-9!"
IP = "203.0.113.5"


class _Redis:
    def __init__(self):
        self.data = {}

    def set(self, key, value, ex=None, nx=False):
        if nx and key in self.data:
            return None
        self.data[key] = value
        return True

    def get(self, key):
        return self.data.get(key)

    def delete(self, key):
        self.data.pop(key, None)


@pytest.fixture()
def env(monkeypatch):
    # egy közös kapcsolat: a TestClient külön szálon futtatja a végpontokat
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (user_model.User, code_model.MultifactorAuthenticationEmailCode, backup_model.TotpBackupCode):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (self_service, backup_codes, email_code, sessions, security_admin, modify):
        monkeypatch.setattr(module, "SessionLocal", factory)
    redis = _Redis()
    monkeypatch.setattr(self_service.protection, "client", lambda: redis)
    for module in (self_service, security_admin, sessions):
        monkeypatch.setattr(module, "check_mfa_attempt", lambda ip, uid: None)
    monkeypatch.setattr(limits._sends, "check", lambda ip, key: None)
    mailed = []

    class _Mail:
        def __init__(self, ip, types, message_obj):
            self.message = message_obj

        async def __call__(self):
            mailed.append(self.message.email_code)

    monkeypatch.setattr(email_code, "Notifiers", _Mail)
    monkeypatch.setattr(email_code, "EmailMFA", lambda **kw: types.SimpleNamespace(**kw))
    monkeypatch.setattr(core.config, "MAIL_ENABLED", True)
    for name in ("record", "record_defensive"):
        monkeypatch.setattr(modify.audit, name, lambda *a, **kw: None)
    monkeypatch.setattr(backup_codes.audit, "record", lambda *a, **kw: None)
    monkeypatch.setattr(backup_codes, "_notify", lambda *a: None)
    monkeypatch.setattr(modify.account_notices, "credential_changes", lambda *a, **kw: None)
    monkeypatch.setattr(modify.email_revert, "holder", lambda db, email: None)
    monkeypatch.setattr(user_service, "ModifyUserEmail",
                        lambda ip, user_id, email: modify.ModifyUser(ip=ip, user_id=user_id, email=email))
    monkeypatch.setattr(user_service, "CheckUserIdExists", lambda **kw: True)
    monkeypatch.setattr(user_service, "AccessTokenUserID", lambda ip, access_token: env_user["id"])
    monkeypatch.setattr(user_service, "ModifyUserPassword",
                        lambda ip, user_id, password: modify.ModifyUser(ip=ip, user_id=user_id, password=password))
    monkeypatch.setattr(user_service.User, "_revoke_other_sessions", classmethod(lambda cls, *a: None))
    env_user: dict = {}
    secret = pyotp.random_base32()
    password_hash = core.passwordmanger.Hasher(PASSWORD)

    def add_user(method=None):
        name = f"u{uuid6.uuid7().hex}"
        with factory() as session:
            user = user_model.User(
                username=name, email=f"{name}@example.com", password=password_hash,
                is_2fa_enable=method is not None, totp_type=method,
                totp_secret=cover.encode(secret) if method == Type.TOTP else None)
            session.add(user)
            session.commit()
            env_user["id"] = user.id
            return user.id

    def get(user_id):
        with factory() as session:
            return session.get(user_model.User, user_id)

    def edit(**fields):
        request = schemas.UserEditProfil(Bearer="token", **fields)
        return user_service.User.postedituserprofil(ip=IP, user=request)

    yield types.SimpleNamespace(add_user=add_user, get=get, edit=edit, secret=secret, mailed=mailed)
    engine.dispose()


def _state(env, user_id):
    user = env.get(user_id)
    return user.is_2fa_enable, user.totp_type


def _refused(call, status=403):
    with pytest.raises(HTTPException) as error:
        call()
    assert error.value.status_code == status


def _now(secret):
    return pyotp.TOTP(secret).now()


def test_totp_is_active_only_after_a_code_proves_the_secret(env):
    user_id = env.add_user()
    setup = env.edit(is_2fa_enable=True, totp_type="totp", current_password=PASSWORD)[-1]
    assert setup["confirmation_required"] == "totp" and setup["uri"].startswith("otpauth://")
    assert _state(env, user_id) == (False, None)
    wrong = "000000" if _now(setup["secret"]) != "000000" else "111111"
    _refused(lambda: self_service.confirm(IP, user_id, wrong))
    assert _state(env, user_id) == (False, None)
    self_service.confirm(IP, user_id, _now(setup["secret"]))
    assert _state(env, user_id) == (True, Type.TOTP)
    assert cover.decode(env.get(user_id).totp_secret) == setup["secret"]
    _refused(lambda: self_service.confirm(IP, user_id, _now(setup["secret"])), 422)


def test_the_code_that_confirmed_the_app_cannot_be_used_again(env):
    user_id = env.add_user()
    secret = env.edit(is_2fa_enable=True, totp_type="totp", current_password=PASSWORD)[-1]["secret"]
    code = _now(secret)
    self_service.confirm(IP, user_id, code)
    _refused(lambda: env.edit(is_2fa_enable=False, current_password=PASSWORD, code=code))
    assert _state(env, user_id) == (True, Type.TOTP)


def test_without_mail_nothing_is_saved_and_the_code_stays_usable(env, monkeypatch):
    user_id = env.add_user(Type.TOTP)
    monkeypatch.setattr(core.config, "MAIL_ENABLED", False)
    code = _now(env.secret)
    _refused(lambda: env.edit(full_name="Anna", totp_type="email", current_password=PASSWORD, code=code), 422)
    assert env.get(user_id).full_name is None and _state(env, user_id) == (True, Type.TOTP)
    env.edit(is_2fa_enable=False, current_password=PASSWORD, code=code)


def test_a_used_up_mail_quota_saves_nothing(env, monkeypatch):
    user_id = env.add_user()

    def full(ip, key):
        raise core.RateLimitError(ip=ip, message="betelt", extra={})

    monkeypatch.setattr(limits._sends, "check", full)
    _refused(lambda: env.edit(full_name="Anna", is_2fa_enable=True, totp_type="email",
                              current_password=PASSWORD), 429)
    assert env.get(user_id).full_name is None and env.mailed == []


@pytest.mark.parametrize("password", [None, "Wrong-Password-1!"])
def test_token_alone_cannot_touch_password_or_2fa(env, password):
    user_id = env.add_user(Type.TOTP)
    before = env.get(user_id).password
    _refused(lambda: env.edit(is_2fa_enable=False, current_password=password, code=_now(env.secret)))
    _refused(lambda: env.edit(newpassword=NEW_PASSWORD, newpassword_rep=NEW_PASSWORD,
                              full_name="Tamado", current_password=password))
    user = env.get(user_id)
    assert (user.password, user.full_name, user.is_2fa_enable) == (before, None, True)


@pytest.mark.parametrize("change", [{"is_2fa_enable": False}, {"totp_type": "email"}])
def test_disable_and_switch_need_the_current_code(env, change):
    user_id = env.add_user(Type.TOTP)
    _refused(lambda: env.edit(current_password=PASSWORD, **change))
    _refused(lambda: env.edit(current_password=PASSWORD, code="000000", **change))
    assert _state(env, user_id) == (True, Type.TOTP)


def test_disable_with_password_and_code(env):
    user_id = env.add_user(Type.TOTP)
    env.edit(is_2fa_enable=False, current_password=PASSWORD, code=_now(env.secret))
    assert _state(env, user_id) == (False, None) and env.get(user_id).totp_secret is None


def test_disable_with_a_backup_code(env):
    user_id = env.add_user(Type.TOTP)
    code = backup_codes.generate(user_id)[0]
    env.edit(is_2fa_enable=False, current_password=PASSWORD, code=code)
    assert _state(env, user_id) == (False, None)
    assert backup_codes.remaining(user_id) == 0


def test_switching_keeps_the_old_factor_until_confirmed(env):
    user_id = env.add_user(Type.TOTP)
    result = env.edit(totp_type="email", current_password=PASSWORD, code=_now(env.secret))
    assert result[-1] == {"confirmation_required": "email"}
    assert _state(env, user_id) == (True, Type.TOTP)
    self_service.confirm(IP, user_id, env.mailed[-1])
    assert _state(env, user_id) == (True, Type.EMAIL) and env.get(user_id).totp_secret is None


def test_email_factor_can_be_disabled_with_a_mailed_code(env):
    user_id = env.add_user(Type.EMAIL)
    self_service.send_current_code(IP, user_id, PASSWORD)
    env.edit(is_2fa_enable=False, current_password=PASSWORD, code=env.mailed[-1])
    assert _state(env, user_id) == (False, None)


def test_sending_the_unchanged_profile_needs_no_password(env):
    user_id = env.add_user(Type.TOTP)
    secret = env.get(user_id).totp_secret
    env.edit(full_name="Uj Nev", is_2fa_enable=True, totp_type="totp")
    user = env.get(user_id)
    assert (user.full_name, user.totp_secret) == ("Uj Nev", secret)


def test_password_change_with_the_current_password(env):
    user_id = env.add_user()
    env.edit(newpassword=NEW_PASSWORD, newpassword_rep=NEW_PASSWORD, current_password=PASSWORD)
    assert core.passwordmanger.Check(env.get(user_id).password, NEW_PASSWORD)


NEW_EMAIL = "uj.cim@example.com"


def test_token_alone_cannot_redirect_the_email_factor(env):
    user_id = env.add_user(Type.EMAIL)
    before = env.get(user_id).email
    _refused(lambda: env.edit(email=NEW_EMAIL))
    _refused(lambda: env.edit(email=NEW_EMAIL, current_password=PASSWORD))
    _refused(lambda: env.edit(email=NEW_EMAIL, current_password=PASSWORD, code="000000x"))
    assert env.get(user_id).email == before


def test_email_change_with_password_and_the_code_from_the_old_address(env):
    user_id = env.add_user(Type.EMAIL)
    self_service.send_current_code(IP, user_id, PASSWORD)
    env.edit(email=NEW_EMAIL, current_password=PASSWORD, code=env.mailed[-1])
    assert env.get(user_id).email == NEW_EMAIL


def test_email_change_without_2fa_needs_the_password_only(env):
    user_id = env.add_user()
    _refused(lambda: env.edit(email=NEW_EMAIL))
    env.edit(email=NEW_EMAIL, current_password=PASSWORD)
    assert env.get(user_id).email == NEW_EMAIL


def test_unchanged_email_needs_no_password(env):
    user_id = env.add_user(Type.TOTP)
    env.edit(email=env.get(user_id).email, full_name="Uj Nev")
    assert env.get(user_id).full_name == "Uj Nev"


@pytest.fixture()
def web(env, monkeypatch):
    """A /oauth/security oldal valódi végpontokon, memóriabeli Redis helyett."""
    route = importlib.import_module("api.v1.oauth.security_route")
    page = importlib.import_module("services.oauth.security_page")
    authenticate = importlib.import_module("services.oauth.authenticate")
    sessions_store: dict[str, dict] = {}
    monkeypatch.setattr(page.store, "save_security_session", sessions_store.__setitem__)
    monkeypatch.setattr(page.store, "get_security_session",
                        lambda sid: dict(sessions_store[sid]) if sid in sessions_store else None)
    monkeypatch.setattr(page.store, "delete_security_session", lambda sid: sessions_store.pop(sid, None))
    monkeypatch.setattr(page, "SessionLocal", self_service.SessionLocal)
    locked: set = set()
    monkeypatch.setattr(page.protection, "admin_locked", lambda user_id: user_id in locked)

    def credentials(ip, email, password):
        with self_service.SessionLocal() as db:
            user = db.query(user_model.User).filter(user_model.User.email == email).first()
        if user is None or password != PASSWORD:
            return None
        method = user.totp_type.value.lower() if user.is_2fa_enable else "totp"
        return authenticate.AuthResult(user_id=user.id, mfa_required=bool(user.is_2fa_enable), mfa_type=method)

    monkeypatch.setattr(authenticate, "authenticate_credentials", credentials)
    monkeypatch.setattr(authenticate, "verify_second_factor",
                        lambda ip, uid, code: pyotp.TOTP(env.secret).verify(code))
    monkeypatch.chdir(Path(__file__).resolve().parents[2] / "app")
    app = FastAPI()
    app.include_router(route.app)
    client = TestClient(app)

    def post(step, **data):
        if sessions_store and "session_id" not in data:
            data["session_id"] = next(iter(sessions_store))
        return client.post(f"/oauth/security/{step}", data=data)

    return types.SimpleNamespace(client=client, post=post, sessions=sessions_store, locked=locked)


def _sign_in(env, web, user_id):
    return web.post("login", email=env.get(user_id).email, password=PASSWORD)


def _shown_secret(html):
    return re.search(r'class="security-secret">([A-Z2-7]+)<', html).group(1)


def test_page_sets_up_the_app_with_qr_and_shows_backup_codes(env, web):
    user_id = env.add_user()
    assert 'action="/oauth/security/login"' in web.client.get("/oauth/security").text
    assert "Jelenleg ki van kapcsolva" in _sign_in(env, web, user_id).text
    setup = web.post("change", action="totp", password=PASSWORD)
    assert "data:image/svg+xml" in setup.text and setup.headers["cache-control"] == "no-store"
    secret = _shown_secret(setup.text)
    wrong = "000000" if _now(secret) != "000000" else "111111"
    assert _shown_secret(web.post("confirm", code=wrong).text) == secret
    assert _state(env, user_id) == (False, None)
    codes = web.post("confirm", code=_now(secret)).text
    assert _state(env, user_id) == (True, Type.TOTP)
    assert codes.count("<li>") == 10 and backup_codes.remaining(user_id) == 10


def test_page_needs_the_second_factor_before_anything(env, web):
    user_id = env.add_user(Type.TOTP)
    assert 'action="/oauth/security/verify"' in _sign_in(env, web, user_id).text
    assert "munkamenet lejárt" in web.post("change", action="off", password=PASSWORD,
                                           code=_now(env.secret)).text
    assert _state(env, user_id) == (True, Type.TOTP)


def test_page_disable_needs_password_and_code(env, web):
    user_id = env.add_user(Type.TOTP)
    _sign_in(env, web, user_id)
    web.post("verify", code=_now(env.secret))
    assert "Hibás jelszó" in web.post("change", action="off", password="x", code=_now(env.secret)).text
    assert "Hibás hitelesítő kód" in web.post("change", action="off", password=PASSWORD, code="000000x").text
    assert _state(env, user_id) == (True, Type.TOTP)
    assert "kikapcsolva" in web.post("change", action="off", password=PASSWORD, code=_now(env.secret)).text
    assert _state(env, user_id) == (False, None)


def test_page_session_dies_when_the_account_gets_locked(env, web):
    user_id = env.add_user()
    _sign_in(env, web, user_id)
    web.locked.add(user_id)
    assert "munkamenet lejárt" in web.post("change", action="email", password=PASSWORD).text
    assert web.sessions == {} and env.mailed == []
