from fastapi import APIRouter, Request
from schemas.IN import RegisterTokenRequest, DeactiveTokenRequest
from services.auth.token.access import AccessTokenCheck
app = APIRouter(prefix="/v1/mobil/")
class Push_Api():
    def __init__(self) -> None:
        pass


    def __registerroute__(self):
        @app.post("/deative")
        def deative(user:DeactiveTokenRequest,request: Request):
            atc:bool|None = AccessTokenCheck(ip=request.headers.get("x-real-ip"),access_token=user.Bearer)
        @app.post("/register")
        def register(user:RegisterTokenRequest):
            pass
