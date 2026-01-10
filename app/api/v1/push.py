from fastapi import APIRouter, Request
from schemas.IN import RegisterTokenRequest, DeactiveTokenRequest
from services.auth.token.access import AccessTokenCheck
from services.notifiers.Push import PushRegister, PushDeactive
from core import AuthenticationError
from utils import GetUserId
app = APIRouter(
    prefix="/v1/mobil/",
    tags=["Push"])
class Push_Api():
    def __init__(self) -> None:
        self.__registerroute()

    def __registerroute(self):
        @app.post("/deative")
        def deative(user:DeactiveTokenRequest,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None and user.Bearer:
                atc = AccessTokenCheck(ip=ip,access_token=user.Bearer)
                if atc == True: # pyright: ignore[reportUnnecessaryComparison]
                    user_id = GetUserId(ip=ip,access_token=user.Bearer)()
                    if type(user_id) == str:
                        push_deactive = PushDeactive(ip=ip,user_id=user_id,push_token=user.token)()
                        if push_deactive != None:
                            return push_deactive
                else:
                    raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{user.Bearer}) Push token regisztráció elutasítva.")

        @app.post("/register")
        def register(user:RegisterTokenRequest,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None and user.Bearer:
                atc = AccessTokenCheck(ip=ip,access_token=user.Bearer)
                if atc == True: # pyright: ignore[reportUnnecessaryComparison]
                    return PushRegister(ip,user)()
                else:
                    raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{user.Bearer}) Push token regisztráció elutasítva.")
