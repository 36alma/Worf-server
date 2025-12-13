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
            if request.headers.get("x-real-ip") and user.Bearer:
                atc = AccessTokenCheck(ip=request.headers.get("x-real-ip"),access_token=user.Bearer)
        @app.post("/register")
        def register(user:RegisterTokenRequest,request: Request):
            ip = request.headers.get("x-real-ip")
            if ip != None and user.Bearer:
                atc = AccessTokenCheck(ip=ip,access_token=user.Bearer)
                if atc == True:
                    push_register = PushRegister(ip,user)
                    return push_register.add_db()
                else:
                    raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{user.Bearer}) Push token regisztráció elutasítva.")
