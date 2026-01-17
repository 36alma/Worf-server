from fastapi import APIRouter, Request,Depends
from fastapi.responses import FileResponse
from fastapi_limiter.depends import RateLimiter
from core import logger
app = APIRouter(
    prefix="/v1/oauth", 
    tags=["Oauth"],
    dependencies=[Depends(RateLimiter(times=1500,minutes=30))]
)
class Oauth_Frontend_Route():
    def __init__(self) -> None:
        logger.debug(True,"OAuth_FrontEnd_Api initialized")
        self.__registerRouter()
    def __registerRouter(self):
        @app.get("/login")
        def login(request: Request): # pyright: ignore[reportUnusedFunction]
            return {"JSON"}
        @app.get("/logout")
        def logout(request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/register')
        def register(request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/forgot-password')
        def forgot_password(request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/reset-password')
        def reset_password(request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/verify-email/{email_verification_token}')
        def verify_email(email_verification_token: str,request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/multi-factor-authentication')
        def multi_factor_authentication(multi_factor_token: str,request: Request): # pyright: ignore[reportUnusedFunction]
            pass
        @app.get('/privacypolicy')
        def get_privacypolicy():
            return FileResponse(
                "conf/docs/privacypolicy/privacypolicy.pdf",
                media_type="application/pdf",
                headers={"Content-Disposition": "inline; filename=privacypolicy.pdf"},
                filename="privacypolicy.pdf"
            )
        @app.get('/termsandconditions')
        def get_termsandconditions():
            return FileResponse(
                "conf/docs/termsandconditions/termsandconditions.pdf",
                media_type="application/pdf",
                headers={"Content-Disposition": "inline; filename=termsandconditions.pdf"},
                filename="termsandconditions.pdf"
            )

oauth_frontend = Oauth_Frontend_Route()