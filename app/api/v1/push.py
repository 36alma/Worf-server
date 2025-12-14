from fastapi import APIRouter, Request
from schemas.IN import RegisterTokenRequest, DeactiveTokenRequest
from services.auth.token.access import AccessTokenCheck
from services.notifiers.Push import PushRegister, PushDeactive
from core import AuthenticationError
from utils import GetUserId
app = APIRouter(prefix="/v1/mobil/")
class Push_Api():
    def __init__(self) -> None:
        self.__registerroute__()


    def __registerroute__(self):
        @app.post("/deative")
        def deative(user:DeactiveTokenRequest,request: Request):
            ip = request.headers.get("x-real-ip")
            if ip != None and user.Bearer:
                atc = AccessTokenCheck(ip=ip,access_token=user.Bearer)
                if atc == True:
                    user_id = GetUserId(ip=ip,access_token=user.Bearer)()
                    if type(user_id) == str:
                        push_deactive = PushDeactive(ip=ip,user_id=user_id,push_token=user.token)
                else:
                    raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{user.Bearer}) Push token regisztráció elutasítva.")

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
