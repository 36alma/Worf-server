from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from utils.rate_limiter import rate_limit
from core import logger, AuthenticationError, UserNotFoundError,config,FeatureDisabledError
from utils import GetIP, RenderHTML
from schemas.IN.user_schema import UserVerifyEmail
from services.auth.auth import Auth


class _EmailVerifySuccessQuery(BaseModel):
    success: bool = True


class _EmailVerifyErrorQuery(BaseModel):
    error: bool = True
    error_message: str = "A megerősítő link érvénytelen vagy lejárt. Kérjük, próbálja újra."
app = APIRouter(
    prefix="/v1/oauth",
    tags=["Oauth"],
    dependencies=[Depends(rate_limit(1500, 30))]
)


class Oauth_Frontend_Route():
    def __init__(self) -> None:
        logger.debug(True, "OAuth_FrontEnd_Api initialized")
        self._registerRouter()

    def _registerRouter(self):
        @app.get("/login")
        def login(request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            html = RenderHTML(
                request=request,
                ip=ip,
                folder="conf/templates/auth",
                filename="login.html")()
            return html
        if config.OPEN_REGISTER == True:
            @app.get('/register')
            def register(request: Request):  # pyright: ignore[reportUnusedFunction]
                ip = GetIP(request)
                html = RenderHTML(
                        request=request,
                        ip=ip,
                        folder="conf/templates/auth",
                        filename="register.html")()
                return html

        @app.get('/forgot-password')
        def forgot_password(request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            html = RenderHTML(
                request=request,
                ip=ip,
                folder="conf/templates/auth",
                filename="forget-password.html")()
            return html

        @app.get('/reset-password')
        # pyright: ignore[reportUnusedFunction]
        def reset_password(request: Request, reset_token: str = Query(...,  # pyright: ignore[reportUnusedFunction]
                           min_length=43, max_length=43, description="Password reset token")):
            ip = GetIP(request)
            if Auth().check_reset_token(ip=ip, reset_token=reset_token):
                html = RenderHTML(
                    request=request,
                    ip=ip,
                    folder="conf/templates/auth",
                    filename="reset-password.html")()
                return html

        @app.get('/verify-email/{email_verification_token}')
        # pyright: ignore[reportUnusedFunction]
        def verify_email(email_verification_token: str, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            try:
                result = Auth().verify_email(
                    ip=ip,
                    user=UserVerifyEmail(email_verification_token=email_verification_token)
                )
                if result:
                    return RenderHTML(
                        request=request,
                        ip=ip,
                        folder="conf/templates/auth",
                        filename="verify-email.html",
                        query=_EmailVerifySuccessQuery()
                    )()
            except (AuthenticationError, UserNotFoundError) as e:
                error_msg = str(e)
            except Exception:
                error_msg = "A megerősítés sikertelen. Kérjük, próbálja újra később."

            return RenderHTML(
                request=request,
                ip=ip,
                folder="conf/templates/auth",
                filename="verify-email.html",
                query=_EmailVerifyErrorQuery(error_message=error_msg)
            )()

        @app.get('/multi-factor-authentication')
        # pyright: ignore[reportUnusedFunction]
        def multi_factor_authentication(multi_factor_token: str, request: Request):
            pass

        @app.get('/privacypolicy')
        def get_privacypolicy():  # pyright: ignore[reportUnusedFunction]
            return FileResponse(
                "conf/docs/privacypolicy/privacypolicy.pdf",
                media_type="application/pdf",
                headers={"Content-Disposition": "inline; filename=privacypolicy.pdf"},
                filename="privacypolicy.pdf"
            )

        @app.get('/termsandconditions')
        def get_termsandconditions():  # pyright: ignore[reportUnusedFunction]
            return FileResponse(
                "conf/docs/termsandconditions/termsandconditions.pdf",
                media_type="application/pdf",
                headers={"Content-Disposition": "inline; filename=termsandconditions.pdf"},
                filename="termsandconditions.pdf"
            )


oauth_frontend = Oauth_Frontend_Route()
