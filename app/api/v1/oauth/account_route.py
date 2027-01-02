"""Emailből nyíló OAuth fiók-oldalak (authorization request nélkül): jelszó-visszaállítás és
email-megerősítés, valamint a regisztrációnál hivatkozott jogi dokumentumok.

A login/regisztráció/elfelejtett jelszó az /oauth/authorize flow lépései (authorize_route.py).
Ezeket a linkeket a natív JSON API (/v1/auth/forget-password, email-megerősítés) is kiküldi,
ezért a router az OAUTH_ENABLED-től függetlenül be van kötve.
"""
from typing import Any

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from core import logger
from services.oauth import account
from utils import GetIP, RenderHTML
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth", tags=["OAuth"])
# A kivezetett /v1/oauth/* oldalak közül csak a jogi PDF-ek régi címe él tovább (az app
# még ezekre linkel): tartós átirányítás az /oauth/* címre, más régi útvonal nincs.
legacy_app = APIRouter(prefix="/v1/oauth", include_in_schema=False)
_TPL_FOLDER = "conf/templates/oauth"


class _ResetCtx(BaseModel):
    reset_token: str
    error: str = ""


class _RevertCtx(BaseModel):
    token: str


class _NoticeCtx(BaseModel):
    title: str
    message: str
    success: bool


def _render(request: Request, ip: str, filename: str, ctx: BaseModel) -> Any:
    return RenderHTML(request=request, ip=ip, folder=_TPL_FOLDER, filename=filename, query=ctx)()


def _pdf(path: str, filename: str) -> FileResponse:
    return FileResponse(path, media_type="application/pdf", filename=filename,
                        headers={"Content-Disposition": f"inline; filename={filename}"})


def _handle_reset_page(request: Request, reset_token: str) -> Any:
    ip = GetIP(request)
    try:
        account.check_reset_token(ip, reset_token)
    except account.AccountError as exc:
        return _render(request, ip, "notice.html", _NoticeCtx(
            title="Jelszó-visszaállítás", message=exc.message, success=False))
    return _render(request, ip, "reset-password.html", _ResetCtx(reset_token=reset_token))


def _handle_reset_submit(request: Request, reset_token: str, newpassword: str,
                         newpassword_rep: str) -> Any:
    ip = GetIP(request)
    try:
        account.reset_password(ip, reset_token=reset_token, newpassword=newpassword,
                               newpassword_rep=newpassword_rep)
    except account.AccountError as exc:
        return _render(request, ip, "reset-password.html",
                       _ResetCtx(reset_token=reset_token, error=exc.message))
    return _render(request, ip, "notice.html", _NoticeCtx(
        title="Jelszó módosítva",
        message="Az új jelszavad beállítottuk. Térj vissza az alkalmazásba, és jelentkezz be.",
        success=True))


def _handle_revert_page(request: Request, token: str) -> Any:
    ip = GetIP(request)
    try:
        account.check_revert_token(token)
    except account.AccountError as exc:
        return _render(request, ip, "notice.html", _NoticeCtx(
            title="E-mail-csere visszavonása", message=exc.message, success=False))
    return _render(request, ip, "revert-email.html", _RevertCtx(token=token))


def _handle_revert_submit(request: Request, token: str) -> Any:
    ip = GetIP(request)
    try:
        account.revert_email(ip, token)
    except account.AccountError as exc:
        return _render(request, ip, "notice.html", _NoticeCtx(
            title="E-mail-csere visszavonása", message=exc.message, success=False))
    return _render(request, ip, "notice.html", _NoticeCtx(
        title="Visszaállítva",
        message="A régi e-mail-címed visszaállítottuk. Küldtünk rá egy levelet az új jelszó beállításához.",
        success=True))


def _handle_verify_email(request: Request, email_verification_token: str) -> Any:
    ip = GetIP(request)
    try:
        account.verify_email(ip, email_verification_token)
    except account.AccountError as exc:
        return _render(request, ip, "notice.html", _NoticeCtx(
            title="Email megerősítés", message=exc.message, success=False))
    return _render(request, ip, "notice.html", _NoticeCtx(
        title="Email cím megerősítve", message="Köszönjük! Az email címed megerősítettük.",
        success=True))


class OAuth_Account_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Account_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.get("/reset-password", dependencies=[Depends(rate_limit(30, 60))])
        def reset_password_page(  # pyright: ignore[reportUnusedFunction]
            request: Request, reset_token: str = Query("", max_length=128),
        ) -> Any:
            return _handle_reset_page(request, reset_token)

        @app.post("/reset-password", dependencies=[Depends(rate_limit(10, 60))])
        def reset_password_submit(  # pyright: ignore[reportUnusedFunction]
            request: Request, reset_token: str = Form(..., max_length=128),
            newpassword: str = Form(..., max_length=256),
            newpassword_rep: str = Form(..., max_length=256),
        ) -> Any:
            return _handle_reset_submit(request, reset_token, newpassword, newpassword_rep)

        # A visszavonás csak gombnyomásra történik: a levélszűrők maguk is megnyitják a linkeket.
        @app.get("/revert-email", dependencies=[Depends(rate_limit(30, 60))])
        def revert_email_page(  # pyright: ignore[reportUnusedFunction]
            request: Request, token: str = Query("", max_length=128),
        ) -> Any:
            return _handle_revert_page(request, token)

        @app.post("/revert-email", dependencies=[Depends(rate_limit(10, 60))])
        def revert_email_submit(  # pyright: ignore[reportUnusedFunction]
            request: Request, token: str = Form(..., max_length=128),
        ) -> Any:
            return _handle_revert_submit(request, token)

        @app.get("/verify-email/{email_verification_token}",
                 dependencies=[Depends(rate_limit(30, 60))])
        def verify_email_page(  # pyright: ignore[reportUnusedFunction]
            request: Request, email_verification_token: str,
        ) -> Any:
            return _handle_verify_email(request, email_verification_token)

        @app.get("/privacypolicy", dependencies=[Depends(rate_limit(120, 60))])
        def privacypolicy() -> FileResponse:  # pyright: ignore[reportUnusedFunction]
            return _pdf("conf/docs/privacypolicy/privacypolicy.pdf", "privacypolicy.pdf")

        @app.get("/termsandconditions", dependencies=[Depends(rate_limit(120, 60))])
        def termsandconditions() -> FileResponse:  # pyright: ignore[reportUnusedFunction]
            return _pdf("conf/docs/termsandconditions/termsandconditions.pdf",
                        "termsandconditions.pdf")

        @legacy_app.get("/privacypolicy")
        def legacy_privacypolicy() -> RedirectResponse:  # pyright: ignore[reportUnusedFunction]
            return RedirectResponse(url="/oauth/privacypolicy", status_code=308)

        @legacy_app.get("/termsandconditions")
        def legacy_termsandconditions() -> RedirectResponse:  # pyright: ignore[reportUnusedFunction]
            return RedirectResponse(url="/oauth/termsandconditions", status_code=308)


oauth_account_route = OAuth_Account_Route()
