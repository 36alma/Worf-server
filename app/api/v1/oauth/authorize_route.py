"""GET/POST /oauth/authorize — interaktív consent flow (kombinált login+consent).

Cookie-mentes: a pending authorization request Redisben él (request_id), ami rejtett
mezőkben utazik a login -> (MFA) -> consent lépéseken át. Jóváhagyáskor authorization
code kiadása és redirect a kliens redirect_uri-jára.

A login lépésből elérhető a regisztráció és az elfelejtett jelszó is (POST /authorize/page):
a request_id itt is csak POST-törzsben utazik, sosem URL-ben (előzmények, logok, Referer).
A webes bejelentkezés kizárólag ezen a flow-n át történik.
"""
from typing import Any, Optional
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from core import config, logger
from services.auth.owner_confirmation import OWNER_CONFIRMATION_MESSAGE
from services.oauth import account, authenticate, authorize_service, cimd, client_validation, scope_catalog
from utils import GetIP, RenderHTML
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth", tags=["OAuth"])
_TPL_FOLDER = "conf/templates/oauth"
_SESSION_EXPIRED = "A munkamenet lejárt vagy érvénytelen. Kérlek, kezdd újra a folyamatot."
_CODE_RESENT = "Új kódot küldtünk emailben. A korábbi kód már nem érvényes."
_TOO_MANY_CODES = "Túl sok kódot kértél. Használd a legutóbbi emailben kapott kódot, vagy próbáld később."


class _LoginCtx(BaseModel):
    request_id: str
    error: str = ""
    notice: str = ""
    email: str = ""


class _RegisterCtx(BaseModel):
    request_id: str
    error: str = ""
    fullname: str = ""
    email: str = ""


class _ForgotCtx(BaseModel):
    request_id: str
    error: str = ""
    email: str = ""


class _MfaCtx(BaseModel):
    request_id: str
    error: str = ""
    notice: str = ""
    method: str = "totp"


class _ConsentCtx(BaseModel):
    request_id: str
    client_name: str
    scopes: list[str]
    # CIMD (docs/oauth_cimd_migration_terv_hu.md) klienseknél a `client_name` önigazoló
    # (a kliens saját állítása) — a domain a valódi bizalmi horgony, ezt kell prominensen
    # mutatni. DCR/kézi (UUID client_id) kliensnél üres marad, a mai UI nem változik.
    client_origin: str = ""
    # Csak megjelenítés: ugyanazok a scope-ok témakörönként, magyar megnevezéssel.
    scope_groups: list[scope_catalog.ScopeGroup] = []


class _ErrorCtx(BaseModel):
    message: str


def _render(request: Request, ip: str, filename: str, ctx: BaseModel):
    return RenderHTML(request=request, ip=ip, folder=_TPL_FOLDER, filename=filename, query=ctx)()


def _consent_ctx(request_id: str, req: dict[str, Any]) -> _ConsentCtx:
    client_id: object = req.get("client_id", "")
    origin = ""
    if isinstance(client_id, str) and cimd.is_cimd_client_id(client_id):
        origin = urlsplit(client_id).hostname or ""
    ctx = _ConsentCtx(request_id=request_id, client_name=req.get("client_name", ""),
                      scopes=req.get("scope", []), client_origin=origin)
    ctx.scope_groups = scope_catalog.group_scopes(ctx.scopes)
    return ctx


def _after_login(request: Request, ip: str, request_id: str, req: dict[str, Any]) -> Any:
    """Sikeres belépés (és 2FA) után: saját alkalmazásnál nincs mit jóváhagyni, a belépés maga az engedély."""
    if client_validation.is_first_party(str(req.get("client_id", ""))):
        return _handle_consent(request, request_id, "approve")
    return _render(request, ip, "consent.html", _consent_ctx(request_id, req))


def _handle_authorize(request: Request, params: dict[str, Optional[str]]):
    ip = GetIP(request)
    try:
        request_id, _client, _scopes = authorize_service.prepare_authorization_request(
            ip, **params)
    except authorize_service.AuthorizePageError as exc:
        return _render(request, ip, "error.html", _ErrorCtx(message=exc.message))
    except authorize_service.AuthorizeRedirectError as exc:
        return RedirectResponse(url=exc.url(), status_code=303)
    return _render(request, ip, "login.html", _LoginCtx(request_id=request_id))


def _is_pending_login(request_id: str) -> bool:
    """Még be nem jelentkezett (pending_login) kérés — csak ebben az állapotban érhető el a
    login/regisztráció/elfelejtett jelszó oldal."""
    req = authorize_service.get_request(request_id)
    return req is not None and req.get("status") == "pending_login"


def _handle_page(request: Request, request_id: str, page: str) -> Any:
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if page == "login" and req is not None and req.get("status") == "pending_mfa":
        authorize_service.restart_login(request_id, req)
    if not _is_pending_login(request_id):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    if page == "register" and config.OPEN_REGISTER is True:
        return _render(request, ip, "register.html", _RegisterCtx(request_id=request_id))
    if page == "forgot-password":
        return _render(request, ip, "forgot-password.html", _ForgotCtx(request_id=request_id))
    return _render(request, ip, "login.html", _LoginCtx(request_id=request_id))


def _handle_register(request: Request, request_id: str, form: dict[str, str],
                     accept_terms: bool) -> Any:
    ip = GetIP(request)
    if not _is_pending_login(request_id):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    try:
        account.register(ip, fullname=form["fullname"], email=form["email"],
                         password=form["password"], password_rep=form["password_rep"],
                         accept_terms=accept_terms)
    except account.AccountError as exc:
        return _render(request, ip, "register.html", _RegisterCtx(
            request_id=request_id, error=exc.message, fullname=form["fullname"], email=form["email"]))
    return _render(request, ip, "login.html", _LoginCtx(
        request_id=request_id, notice=account.REGISTER_DONE, email=form["email"].strip()))


def _handle_forgot_password(request: Request, request_id: str, email: str) -> Any:
    ip = GetIP(request)
    if not _is_pending_login(request_id):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    try:
        account.forgot_password(ip, email)
    except account.AccountError as exc:
        return _render(request, ip, "forgot-password.html",
                       _ForgotCtx(request_id=request_id, error=exc.message, email=email))
    return _render(request, ip, "login.html", _LoginCtx(
        request_id=request_id, notice=account.FORGOT_DONE, email=email.strip()))


def _send_email_code(ip: str, user_id: UUID) -> str:
    """Kiküldi a 2FA kódot; a felhasználónak szánt hibaüzenettel tér vissza (siker: üres)."""
    try:
        authenticate.send_email_factor(ip, user_id)
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        return _TOO_MANY_CODES
    return ""


def _handle_resend_mfa(request: Request, request_id: str) -> Any:
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if (req is None or req.get("status") != "pending_mfa" or req.get("mfa_type") != "email"
            or not req.get("user_id")):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    error = _send_email_code(ip, UUID(str(req["user_id"])))
    # a kérés TTL-je megújul, hogy az új kód beírására is legyen idő
    authorize_service.refresh_request(request_id, req)
    return _render(request, ip, "mfa.html", _MfaCtx(
        request_id=request_id, method="email", error=error, notice="" if error else _CODE_RESENT))


def _handle_authenticate(request: Request, request_id: str, email: str, password: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None:
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    result = authenticate.authenticate_credentials(ip, email, password)
    if result is None:
        return _render(request, ip, "login.html", _LoginCtx(
            request_id=request_id, error="Hibás email vagy jelszó.", email=email))
    if result.owner_confirmation_required:
        return _render(request, ip, "login.html", _LoginCtx(
            request_id=request_id, error=OWNER_CONFIRMATION_MESSAGE, email=email))
    if result.mfa_required:
        req["mfa_type"] = result.mfa_type
    authorize_service.mark_authenticated(ip, request_id, req, result.user_id, result.mfa_required)
    if result.mfa_required:
        error = _send_email_code(ip, result.user_id) if result.mfa_type == "email" else ""
        return _render(request, ip, "mfa.html",
                       _MfaCtx(request_id=request_id, method=result.mfa_type, error=error))
    return _after_login(request, ip, request_id, req)


def _handle_verify_mfa(request: Request, request_id: str, totp_number: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None or req.get("status") != "pending_mfa" or not req.get("user_id"):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    method = str(req.get("mfa_type") or "totp")
    error = "Érvénytelen kód."
    try:
        valid = authenticate.verify_second_factor(ip, UUID(str(req["user_id"])), totp_number)
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        valid, error = False, "Túl sok próbálkozás. Próbáld újra később."
    if not valid:
        return _render(request, ip, "mfa.html",
                       _MfaCtx(request_id=request_id, method=method, error=error))
    authorize_service.mark_mfa_verified(request_id, req)
    return _after_login(request, ip, request_id, req)


def _handle_consent(request: Request, request_id: str, action: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None or req.get("status") != "pending_consent" or not req.get("user_id"):
        logger.auth(ip, {"event": "OAuthConsentRejected", "req_found": req is not None,
                         "status": req.get("status") if req else None},
                    "Session lejárt/érvénytelen a consent lépésnél.")
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    if action != "approve":
        logger.auth(ip, {"event": "OAuthConsentDenied"},
                    "A felhasználó elutasította a hozzáférést.")
        return RedirectResponse(url=authorize_service.deny_redirect_url(req), status_code=303)
    try:
        url = authorize_service.issue_code(ip, request_id)
    except authorize_service.AuthorizePageError as exc:
        logger.auth(ip, {"event": "OAuthConsentRejected", "error_type": type(exc).__name__},
                    "Az authorization code kiadása sikertelen.")
        return _render(request, ip, "error.html", _ErrorCtx(message=exc.message))
    logger.auth(ip, {"event": "OAuthConsentApproved"}, "Az OAuth hozzáférés jóváhagyva.")
    return RedirectResponse(url=url, status_code=303)


class OAuth_Authorize_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Authorize_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.get("/authorize", dependencies=[Depends(rate_limit(300, 60))])
        def authorize(  # pyright: ignore[reportUnusedFunction]
            request: Request,
            response_type: Optional[str] = Query(None),
            client_id: Optional[str] = Query(None),
            redirect_uri: Optional[str] = Query(None),
            code_challenge: Optional[str] = Query(None),
            code_challenge_method: Optional[str] = Query(None),
            scope: Optional[str] = Query(None),
            state: Optional[str] = Query(None),
            resource: Optional[str] = Query(None),
        ):
            return _handle_authorize(request, {
                "response_type": response_type, "client_id": client_id,
                "redirect_uri": redirect_uri, "code_challenge": code_challenge,
                "code_challenge_method": code_challenge_method, "scope": scope,
                "state": state, "resource": resource})

        @app.post("/authorize/authenticate", dependencies=[Depends(rate_limit(60, 60))])
        def authenticate_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...),
            email: str = Form(...), password: str = Form(...),
        ):
            return _handle_authenticate(request, request_id, email, password)

        @app.post("/authorize/page", dependencies=[Depends(rate_limit(120, 60))])
        def page_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), page: str = Form(...),
        ) -> Any:
            return _handle_page(request, request_id, page)

        @app.post("/authorize/register", dependencies=[Depends(rate_limit(10, 60))])
        def register_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...),
            fullname: str = Form(..., max_length=200), email: str = Form(..., max_length=254),
            password: str = Form(..., max_length=256), password_rep: str = Form(..., max_length=256),
            accept_terms: bool = Form(False),
        ) -> Any:
            return _handle_register(request, request_id, {
                "fullname": fullname, "email": email,
                "password": password, "password_rep": password_rep}, accept_terms)

        @app.post("/authorize/forgot-password", dependencies=[Depends(rate_limit(10, 60))])
        def forgot_password_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), email: str = Form(..., max_length=254),
        ) -> Any:
            return _handle_forgot_password(request, request_id, email)

        @app.post("/authorize/verify-mfa", dependencies=[Depends(rate_limit(30, 60))])
        def verify_mfa_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), totp_number: str = Form(...),
        ):
            return _handle_verify_mfa(request, request_id, totp_number)

        @app.post("/authorize/resend-mfa", dependencies=[Depends(rate_limit(10, 60))])
        def resend_mfa_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...),
        ) -> Any:
            return _handle_resend_mfa(request, request_id)

        @app.post("/authorize/consent", dependencies=[Depends(rate_limit(60, 60))])
        def consent_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), action: str = Form(...),
        ):
            return _handle_consent(request, request_id, action)


oauth_authorize_route = OAuth_Authorize_Route()
