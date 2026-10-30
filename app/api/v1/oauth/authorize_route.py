"""GET/POST /oauth/authorize — interaktív consent flow (kombinált login+consent).

Cookie-mentes: a pending authorization request Redisben él (request_id), ami rejtett
mezőkben utazik a login -> (MFA) -> consent lépéseken át. Jóváhagyáskor authorization
code kiadása és redirect a kliens redirect_uri-jára.
"""
from typing import Optional
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from core import logger
from services.oauth import authenticate, authorize_service, cimd, scope_catalog
from utils import GetIP, RenderHTML
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth", tags=["OAuth"])
_TPL_FOLDER = "conf/templates/oauth"
_SESSION_EXPIRED = "A munkamenet lejárt vagy érvénytelen. Kérlek, kezdd újra a folyamatot."


class _LoginCtx(BaseModel):
    request_id: str
    error: str = ""


class _MfaCtx(BaseModel):
    request_id: str
    error: str = ""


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


def _consent_ctx(request_id: str, req: dict) -> _ConsentCtx:
    client_id: object = req.get("client_id", "")
    origin = ""
    if isinstance(client_id, str) and cimd.is_cimd_client_id(client_id):
        origin = urlsplit(client_id).hostname or ""
    ctx = _ConsentCtx(request_id=request_id, client_name=req.get("client_name", ""),
                      scopes=req.get("scope", []), client_origin=origin)
    ctx.scope_groups = scope_catalog.group_scopes(ctx.scopes)
    return ctx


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


def _handle_authenticate(request: Request, request_id: str, email: str, password: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None:
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    result = authenticate.authenticate_credentials(ip, email, password)
    if result is None:
        return _render(request, ip, "login.html",
                       _LoginCtx(request_id=request_id, error="Hibás email vagy jelszó."))
    authorize_service.mark_authenticated(ip, request_id, req, result.user_id, result.mfa_required)
    if result.mfa_required:
        return _render(request, ip, "mfa.html", _MfaCtx(request_id=request_id))
    return _render(request, ip, "consent.html", _consent_ctx(request_id, req))


def _handle_verify_mfa(request: Request, request_id: str, totp_number: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None or req.get("status") != "pending_mfa" or not req.get("user_id"):
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    if not authenticate.verify_totp(ip, UUID(str(req["user_id"])), totp_number):
        return _render(request, ip, "mfa.html",
                       _MfaCtx(request_id=request_id, error="Érvénytelen TOTP kód."))
    authorize_service.mark_mfa_verified(request_id, req)
    return _render(request, ip, "consent.html", _consent_ctx(request_id, req))


def _handle_consent(request: Request, request_id: str, action: str):
    ip = GetIP(request)
    req = authorize_service.get_request(request_id)
    if req is None or req.get("status") != "pending_consent" or not req.get("user_id"):
        logger.auth(ip, "OAuthConsentRejected",
                    e=f"(REQUEST_ID:{request_id}) Session lejárt/érvénytelen a consent lépésnél "
                      f"(req_found={req is not None}, status={req.get('status') if req else None}).")
        return _render(request, ip, "error.html", _ErrorCtx(message=_SESSION_EXPIRED))
    if action != "approve":
        logger.auth(ip, "OAuthConsentDenied",
                    e=f"(USER_ID:{req.get('user_id')}) A felhasználó elutasította a hozzáférést.")
        return RedirectResponse(url=authorize_service.deny_redirect_url(req), status_code=303)
    try:
        url = authorize_service.issue_code(ip, request_id)
    except authorize_service.AuthorizePageError as exc:
        logger.auth(ip, "OAuthConsentRejected",
                    e=f"(REQUEST_ID:{request_id}) issue_code hiba: {exc.message}")
        return _render(request, ip, "error.html", _ErrorCtx(message=exc.message))
    logger.auth(ip, "OAuthConsentApproved",
                e=f"(USER_ID:{req.get('user_id')}) Jóváhagyva, redirect: {url}")
    return RedirectResponse(url=url, status_code=303)


class OAuth_Authorize_Route:
    def __init__(self) -> None:
        logger.debug(True, "OAuth_Authorize_Route initialized")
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

        @app.post("/authorize/verify-mfa", dependencies=[Depends(rate_limit(30, 60))])
        def verify_mfa_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), totp_number: str = Form(...),
        ):
            return _handle_verify_mfa(request, request_id, totp_number)

        @app.post("/authorize/consent", dependencies=[Depends(rate_limit(60, 60))])
        def consent_step(  # pyright: ignore[reportUnusedFunction]
            request: Request, request_id: str = Form(...), action: str = Form(...),
        ):
            return _handle_consent(request, request_id, action)


oauth_authorize_route = OAuth_Authorize_Route()
