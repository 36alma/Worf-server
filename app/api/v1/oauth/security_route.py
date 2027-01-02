"""GET/POST /oauth/security — a saját kétlépcsős azonosítás beállítása a böngészőben.

Süti nélküli folyamat, mint az /oauth/authorize: bejelentkezés -> (2FA) -> kezelés. Az azonosító
csak POST-törzsben utazik, a titkot és a tartalék kódokat mutató oldal nem gyorsítótárazható.
"""
from typing import Any
from uuid import UUID

import segno
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel

from core import logger
from services.auth.MFA import self_service
from services.auth.owner_confirmation import OWNER_CONFIRMATION_MESSAGE
from services.oauth import authenticate, security_page
from utils import GetIP, RenderHTML
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth/security", tags=["OAuth"])
_TPL_FOLDER = "conf/templates/oauth"
_SESSION_EXPIRED = "A munkamenet lejárt. Jelentkezz be újra."
_TOO_MANY = "Túl sok próbálkozás. Próbáld újra később."


class _Ctx(BaseModel):
    view: str  # login | mfa | manage | setup | codes
    session_id: str = ""
    error: str = ""
    notice: str = ""
    email: str = ""
    method: str = ""  # a beállított, illetve a beállítás alatt álló 2FA mód
    remaining: int = 0
    secret: str = ""
    qr: str = ""
    codes: list[str] = []


def _render(request: Request, ip: str, ctx: _Ctx) -> Any:
    response = RenderHTML(request=request, ip=ip, folder=_TPL_FOLDER, filename="security.html", query=ctx)()
    response.headers["Cache-Control"] = "no-store"
    return response


def _message(exc: HTTPException) -> str:
    """A felhasználónak szánt hibaszöveg; a nem várt hibákat továbbdobja."""
    if exc.status_code == 429:
        return _TOO_MANY
    if exc.status_code in (403, 422):
        return str(exc.detail)
    raise exc


def _expired(request: Request, ip: str) -> Any:
    return _render(request, ip, _Ctx(view="login", error=_SESSION_EXPIRED))


def _manage(request: Request, ip: str, session_id: str, user_id: UUID,
            error: str = "", notice: str = "") -> Any:
    method, remaining = security_page.overview(user_id)
    return _render(request, ip, _Ctx(view="manage", session_id=session_id, method=method,
                                     remaining=remaining, error=error, notice=notice))


def _setup(request: Request, ip: str, session_id: str, pending: dict[str, Any], error: str = "") -> Any:
    ctx = _Ctx(view="setup", session_id=session_id, method=pending["confirmation_required"], error=error)
    if ctx.method == "totp":
        ctx.secret = pending["secret"]
        ctx.qr = segno.make(pending["uri"]).svg_data_uri(scale=4, dark="#000000", light="#ffffff")
    return _render(request, ip, ctx)


def _handle_login(request: Request, email: str, password: str) -> Any:
    ip = GetIP(request)
    result = authenticate.authenticate_credentials(ip, email, password)
    if result is None:
        return _render(request, ip, _Ctx(view="login", error="Hibás email vagy jelszó.", email=email))
    if result.owner_confirmation_required:
        return _render(request, ip, _Ctx(view="login", error=OWNER_CONFIRMATION_MESSAGE, email=email))
    mfa_type = result.mfa_type if result.mfa_required else None
    session_id = security_page.open_session(result.user_id, mfa_type)
    if mfa_type is None:
        return _manage(request, ip, session_id, result.user_id)
    error = ""
    if mfa_type == "email":
        try:
            authenticate.send_email_factor(ip, result.user_id)
        except HTTPException as exc:
            error = _message(exc)
    return _render(request, ip, _Ctx(view="mfa", session_id=session_id, method=mfa_type, error=error))


def _handle_verify(request: Request, session_id: str, code: str) -> Any:
    ip = GetIP(request)
    data = security_page.load(session_id, "mfa")
    if data is None:
        return _expired(request, ip)
    user_id = UUID(str(data["user_id"]))
    error = "Érvénytelen kód."
    try:
        valid = authenticate.verify_second_factor(ip, user_id, code)
    except HTTPException as exc:
        valid, error = False, _message(exc)
    if not valid:
        return _render(request, ip, _Ctx(
            view="mfa", session_id=session_id, method=str(data["mfa_type"]), error=error))
    security_page.mark_ready(session_id, data)
    return _manage(request, ip, session_id, user_id)


def _handle_change(request: Request, session_id: str, action: str, password: str, code: str) -> Any:
    ip = GetIP(request)
    data = security_page.load(session_id, "ready")
    if data is None:
        return _expired(request, ip)
    user_id = UUID(str(data["user_id"]))
    try:
        result = security_page.change(ip, user_id, action, password, code)
    except HTTPException as exc:
        return _manage(request, ip, session_id, user_id, error=_message(exc))
    if "codes" in result:
        return _render(request, ip, _Ctx(view="codes", session_id=session_id, codes=result["codes"]))
    if result:
        return _setup(request, ip, session_id, result)
    return _manage(request, ip, session_id, user_id, notice="A kétlépcsős azonosítás kikapcsolva.")


def _handle_confirm(request: Request, session_id: str, code: str) -> Any:
    ip = GetIP(request)
    data = security_page.load(session_id, "ready")
    if data is None:
        return _expired(request, ip)
    user_id = UUID(str(data["user_id"]))
    try:
        codes = security_page.confirm(ip, user_id, code)
    except HTTPException as exc:
        error = _message(exc)
        pending = self_service.pending_setup(user_id)
        if pending is None:
            return _manage(request, ip, session_id, user_id, error=error)
        return _setup(request, ip, session_id, pending, error)
    if codes:
        return _render(request, ip, _Ctx(view="codes", session_id=session_id, codes=codes,
                                         notice="A kétlépcsős azonosítás bekapcsolva."))
    return _manage(request, ip, session_id, user_id, notice="A kétlépcsős azonosítás bekapcsolva.")


def _handle_page(request: Request, session_id: str, send_code: bool) -> Any:
    """Vissza a kezelő oldalra, illetve emailes kód küldése a módosításhoz."""
    ip = GetIP(request)
    data = security_page.load(session_id, "ready")
    if data is None:
        return _expired(request, ip)
    user_id = UUID(str(data["user_id"]))
    if not send_code:
        return _manage(request, ip, session_id, user_id)
    try:
        security_page.send_code(ip, user_id)
    except HTTPException as exc:
        return _manage(request, ip, session_id, user_id, error=_message(exc))
    return _manage(request, ip, session_id, user_id, notice="A kódot elküldtük emailben.")


class OAuth_Security_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Security_Route initialized")
        self._register_login()
        self._register_manage()

    def _register_login(self) -> None:
        @app.get("", dependencies=[Depends(rate_limit(120, 60))])
        def security(request: Request) -> Any:  # pyright: ignore[reportUnusedFunction]
            return _render(request, GetIP(request), _Ctx(view="login"))

        @app.post("/login", dependencies=[Depends(rate_limit(60, 60))])
        def login(  # pyright: ignore[reportUnusedFunction]
            request: Request, email: str = Form(..., max_length=254),
            password: str = Form(..., max_length=256),
        ) -> Any:
            return _handle_login(request, email, password)

        @app.post("/verify", dependencies=[Depends(rate_limit(30, 60))])
        def verify(  # pyright: ignore[reportUnusedFunction]
            request: Request, session_id: str = Form(..., max_length=64),
            code: str = Form(..., max_length=32),
        ) -> Any:
            return _handle_verify(request, session_id, code)

    def _register_manage(self) -> None:
        @app.post("/change", dependencies=[Depends(rate_limit(30, 60))])
        def change(  # pyright: ignore[reportUnusedFunction]
            request: Request, session_id: str = Form(..., max_length=64),
            action: str = Form(..., max_length=16), password: str = Form("", max_length=256),
            code: str = Form("", max_length=32),
        ) -> Any:
            return _handle_change(request, session_id, action, password, code)

        @app.post("/confirm", dependencies=[Depends(rate_limit(30, 60))])
        def confirm(  # pyright: ignore[reportUnusedFunction]
            request: Request, session_id: str = Form(..., max_length=64),
            code: str = Form(..., max_length=16),
        ) -> Any:
            return _handle_confirm(request, session_id, code)

        @app.post("/page", dependencies=[Depends(rate_limit(60, 60))])
        def page(  # pyright: ignore[reportUnusedFunction]
            request: Request, session_id: str = Form(..., max_length=64),
        ) -> Any:
            return _handle_page(request, session_id, send_code=False)

        @app.post("/send-code", dependencies=[Depends(rate_limit(10, 60))])
        def send_code(  # pyright: ignore[reportUnusedFunction]
            request: Request, session_id: str = Form(..., max_length=64),
        ) -> Any:
            return _handle_page(request, session_id, send_code=True)


oauth_security_route = OAuth_Security_Route()
