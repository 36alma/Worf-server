"""OAuth fiók-oldalak: regisztráció, elfelejtett jelszó, jelszó-visszaállítás, email-megerősítés
(szolgáltatás + form-végpontok), és hogy a régi /v1/oauth/* HTML-oldalak ki vannak kötve."""
import importlib
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

account = importlib.import_module("services.oauth.account")
authorize_route = importlib.import_module("api.v1.oauth.authorize_route")
account_route = importlib.import_module("api.v1.oauth.account_route")
config = importlib.import_module("core").config

APP_DIR = Path(__file__).resolve().parents[2] / "app"
RESET_TOKEN = "a" * 43
STRONG = "Er0s!Jelszo"


class _FakeAuth:
    """Az Auth homlokzat helyettesítője: rögzíti a hívásokat, opcionálisan kivételt dob."""

    calls: list[tuple[str, object]] = []
    raises: Exception | None = None
    result: object = {"message": "ok"}

    def _call(self, name: str, payload: object) -> object:
        _FakeAuth.calls.append((name, payload))
        if _FakeAuth.raises is not None:
            raise _FakeAuth.raises
        return _FakeAuth.result

    def create_user(self, ip, user):
        return self._call("create_user", user)

    def forget_password(self, ip, user):
        return self._call("forget_password", user)

    def check_reset_token(self, ip, reset_token):
        return self._call("check_reset_token", reset_token)

    def reset_password(self, ip, user, reset_token):
        return self._call("reset_password", user)

    def verify_email(self, ip, user):
        return self._call("verify_email", user)


@pytest.fixture
def fake_auth(monkeypatch):
    _FakeAuth.calls, _FakeAuth.raises, _FakeAuth.result = [], None, {"message": "ok"}
    monkeypatch.setattr(account, "Auth", _FakeAuth)
    return _FakeAuth


@pytest.fixture
def open_register(monkeypatch):
    monkeypatch.setattr(config, "OPEN_REGISTER", True)


def _register(**over):
    params = {"fullname": "Minta Anna", "email": "anna@example.com", "password": STRONG,
              "password_rep": STRONG, "accept_terms": True}
    params.update(over)
    account.register("1.2.3.4", **params)


# --- szolgáltatás ---------------------------------------------------------------------------

def test_register_is_refused_when_open_register_is_off(fake_auth, monkeypatch):
    monkeypatch.setattr(config, "OPEN_REGISTER", False)
    with pytest.raises(account.AccountError):
        _register()
    assert fake_auth.calls == []


@pytest.mark.parametrize("over", [
    {"accept_terms": False},
    {"password_rep": STRONG + "x"},
    {"password": "gyenge", "password_rep": "gyenge"},
])
def test_register_validates_before_calling_the_service(fake_auth, open_register, over):
    with pytest.raises(account.AccountError):
        _register(**over)
    assert fake_auth.calls == []


def test_register_passes_the_form_to_the_native_service(fake_auth, open_register):
    _register(fullname="  Minta Anna ", email=" anna@example.com ")
    name, user = fake_auth.calls[0]
    assert name == "create_user"
    assert (user.fullname, user.email, user.password) == ("Minta Anna", "anna@example.com", STRONG)


def test_register_shows_400_detail_but_hides_other_errors(fake_auth, open_register):
    fake_auth.raises = HTTPException(status_code=400, detail="A megadott teljes név nem érvényes.")
    with pytest.raises(account.AccountError, match="teljes név"):
        _register()
    fake_auth.raises = HTTPException(status_code=500, detail="db internals")
    with pytest.raises(account.AccountError) as exc:
        _register()
    assert "db internals" not in exc.value.message


def test_forgot_password_rejects_malformed_email(fake_auth):
    with pytest.raises(account.AccountError):
        account.forgot_password("1.2.3.4", "nem-email")
    assert fake_auth.calls == []


def test_forgot_password_never_reveals_service_errors(fake_auth):
    fake_auth.raises = HTTPException(status_code=401, detail="Authentication failed.")
    account.forgot_password("1.2.3.4", "anna@example.com")
    assert fake_auth.calls[0][0] == "forget_password"


@pytest.mark.parametrize("token", ["", "rovid", "a" * 44])
def test_reset_token_with_wrong_length_is_rejected_without_lookup(fake_auth, token):
    with pytest.raises(account.AccountError, match="érvénytelen vagy lejárt"):
        account.check_reset_token("1.2.3.4", token)
    assert fake_auth.calls == []


def test_check_reset_token_maps_service_errors(fake_auth):
    fake_auth.raises = HTTPException(status_code=401, detail="Invalid or expired token.")
    with pytest.raises(account.AccountError, match="érvénytelen vagy lejárt"):
        account.check_reset_token("1.2.3.4", RESET_TOKEN)


def test_reset_password_success_and_failures(fake_auth):
    account.reset_password("1.2.3.4", reset_token=RESET_TOKEN, newpassword=STRONG, newpassword_rep=STRONG)
    assert fake_auth.calls[0][1].newpassword == STRONG

    with pytest.raises(account.AccountError, match="nem egyezik"):
        account.reset_password("1.2.3.4", reset_token=RESET_TOKEN, newpassword=STRONG,
                               newpassword_rep=STRONG + "x")
    fake_auth.raises = HTTPException(status_code=401, detail="Invalid or expired token.")
    with pytest.raises(account.AccountError, match="érvénytelen vagy lejárt"):
        account.reset_password("1.2.3.4", reset_token=RESET_TOKEN, newpassword=STRONG,
                               newpassword_rep=STRONG)


def test_verify_email(fake_auth):
    account.verify_email("1.2.3.4", "tok")
    assert fake_auth.calls[0][1].email_verification_token == "tok"
    fake_auth.result = None
    with pytest.raises(account.AccountError):
        account.verify_email("1.2.3.4", "tok")
    with pytest.raises(account.AccountError):
        account.verify_email("1.2.3.4", "x" * 257)


# --- form-végpontok --------------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    """Csak az OAuth routerekből épített mini alkalmazás; a sablonok miatt cwd=app/."""
    monkeypatch.chdir(APP_DIR)
    application = FastAPI()
    application.include_router(authorize_route.app)
    application.include_router(account_route.app)
    application.include_router(account_route.legacy_app)
    return TestClient(application, raise_server_exceptions=False)


@pytest.fixture
def pending(monkeypatch):
    requests = {"rid-1": {"status": "pending_login", "client_id": "cid"},
                "rid-consent": {"status": "pending_consent", "client_id": "cid", "user_id": "u"}}
    monkeypatch.setattr(authorize_route.authorize_service, "get_request", requests.get)
    return requests


def test_login_page_links_forgot_password_and_register_via_post(client, pending, open_register):
    html = client.post("/oauth/authorize/page", data={"request_id": "rid-1", "page": "login"}).text
    assert 'action="/oauth/authorize/page"' in html
    assert 'value="forgot-password"' in html and 'value="register"' in html
    assert "rid-1" in html


def test_register_link_is_hidden_when_open_register_is_off(client, pending, monkeypatch):
    monkeypatch.setattr(config, "OPEN_REGISTER", False)
    html = client.post("/oauth/authorize/page", data={"request_id": "rid-1", "page": "register"}).text
    assert 'action="/oauth/authorize/authenticate"' in html
    assert 'value="register"' not in html


@pytest.mark.parametrize("request_id", ["missing", "rid-consent"])
def test_pages_require_a_pending_login_request(client, pending, request_id):
    resp = client.post("/oauth/authorize/page", data={"request_id": request_id, "page": "forgot-password"})
    assert "A kérés nem teljesíthető" in resp.text
    assert 'action="/oauth/authorize/forgot-password"' not in resp.text


def test_forgot_password_returns_to_login_with_generic_notice(client, pending, monkeypatch):
    seen = []
    monkeypatch.setattr(account_route.account, "forgot_password", lambda ip, email: seen.append(email))
    html = client.post("/oauth/authorize/forgot-password",
                       data={"request_id": "rid-1", "email": "anna@example.com"}).text
    assert seen == ["anna@example.com"]
    assert account.FORGOT_DONE in html
    assert 'action="/oauth/authorize/authenticate"' in html


def test_register_success_returns_to_login_with_prefilled_email(client, pending, open_register, fake_auth):
    html = client.post("/oauth/authorize/register", data={
        "request_id": "rid-1", "fullname": "Minta Anna", "email": "anna@example.com",
        "password": STRONG, "password_rep": STRONG, "accept_terms": "true"}).text
    assert account.REGISTER_DONE in html
    assert 'value="anna@example.com"' in html
    assert 'action="/oauth/authorize/authenticate"' in html


def test_register_error_rerenders_the_form_without_the_password(client, pending, open_register, fake_auth):
    html = client.post("/oauth/authorize/register", data={
        "request_id": "rid-1", "fullname": "Minta Anna", "email": "anna@example.com",
        "password": STRONG, "password_rep": STRONG}).text
    assert 'action="/oauth/authorize/register"' in html
    assert "ÁSZF" in html
    assert STRONG not in html
    assert fake_auth.calls == []


def test_reset_password_page_flow(client, fake_auth):
    bad = client.get("/oauth/reset-password", params={"reset_token": "rovid"}).text
    assert 'action="/oauth/reset-password"' not in bad

    form = client.get("/oauth/reset-password", params={"reset_token": RESET_TOKEN}).text
    assert 'action="/oauth/reset-password"' in form and f'value="{RESET_TOKEN}"' in form

    done = client.post("/oauth/reset-password", data={
        "reset_token": RESET_TOKEN, "newpassword": STRONG, "newpassword_rep": STRONG}).text
    assert "Jelszó módosítva" in done


def test_verify_email_page(client, fake_auth):
    assert "Email cím megerősítve" in client.get("/oauth/verify-email/tok").text
    fake_auth.result = None
    assert account.VERIFY_INVALID in client.get("/oauth/verify-email/tok").text


@pytest.mark.parametrize("doc", ["privacypolicy", "termsandconditions"])
def test_old_legal_pdf_urls_redirect_permanently_to_oauth(client, doc):
    resp = client.get(f"/v1/oauth/{doc}", follow_redirects=False)
    assert resp.status_code == 308
    assert resp.headers["location"] == f"/oauth/{doc}"
    pdf = client.get(f"/v1/oauth/{doc}")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"


# --- a régi oldalak ki vannak kötve -----------------------------------------------------------

@pytest.fixture(scope="module")
def real_app():
    """A teljes alkalmazás (a `static` mappa miatt az `app/` könyvtárból importálva)."""
    from unittest.mock import patch

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.chdir(APP_DIR)
        with (
            patch("db.schema_check.check_schema_version", return_value=None),
            patch("conf.default.LoadDefaultConfig.__call__", return_value=True),
        ):
            return importlib.reload(importlib.import_module("main")).app


def test_old_html_auth_pages_are_gone_and_oauth_pages_exist(real_app):
    paths = {getattr(route, "path", "") for route in real_app.routes}
    for old in ("/v1/oauth/login", "/v1/oauth/register", "/v1/oauth/forgot-password",
                "/v1/oauth/reset-password", "/v1/oauth/verify-email/{email_verification_token}",
                "/v1/oauth/multi-factor-authentication"):
        assert old not in paths
    for new in ("/oauth/reset-password", "/oauth/verify-email/{email_verification_token}",
                "/oauth/privacypolicy", "/oauth/termsandconditions"):
        assert new in paths


def test_mail_links_point_to_the_oauth_pages():
    reset = (APP_DIR / "conf/notifiers/structures/auth/forget_password.py").read_text(encoding="utf-8")
    verify = (APP_DIR / "conf/templates/notifiers/MAIL/AUTH/email_verify.html").read_text(encoding="utf-8")
    assert "/oauth/reset-password?reset_token=" in reset and "/v1/oauth/" not in reset
    assert "/oauth/verify-email/" in verify and "}}/verify-email/" not in verify
