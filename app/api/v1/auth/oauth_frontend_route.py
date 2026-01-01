from fastapi import APIRouter, Request,Depends
from fastapi_limiter.depends import RateLimiter

app = APIRouter(
    prefix="/v1/oauth", 
    tags=["Oauth"],
    dependencies=[Depends(RateLimiter(times=1500,minutes=30))]
)
class Oauth_Frontend_Route():
    def __init__(self) -> None:
        self.__registerRouter()
    def __registerRouter(self):
        @app.get("/login")
        def login(request: Request): # pyright: ignore[reportUnusedFunction]
            pass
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