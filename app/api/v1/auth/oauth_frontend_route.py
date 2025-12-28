from fastapi import APIRouter, Request
app = APIRouter(prefix="/v1/oauth", tags=["Oauth"])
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