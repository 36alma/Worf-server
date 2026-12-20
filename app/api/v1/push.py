from fastapi import APIRouter, Request
from schemas.IN import RegisterTokenRequest, DeactiveTokenRequest
from services.auth.token.access import AccessTokenCheck
from services.notifiers.Push import PushRegister, PushDeactive
from core import AuthenticationError
from core.logger import redact
from utils import GetIP, GetUserId
app = APIRouter(
    prefix="/v1/mobil/",
    tags=["Push"])


class Push_Api():
    def __init__(self) -> None:
        self._registerroute()

    def _registerroute(self):
        @app.post("/deative")
        # pyright: ignore[reportUnusedFunction]
        def deative(user: DeactiveTokenRequest, request: Request):
            ip = GetIP(request)
            if user.Bearer:
                atc = AccessTokenCheck(ip=ip, access_token=user.Bearer)()  # SECURITY FIX: VULN-001
                if atc:  # pyright: ignore[reportUnnecessaryComparison]
                    user_id = GetUserId(ip=ip, access_token=user.Bearer)()
                    if isinstance(user_id, str):
                        push_deactive = PushDeactive(
                            ip=ip, user_id=user_id, push_token=user.token)()
                        if push_deactive is not None:
                            return push_deactive
                else:
                    raise AuthenticationError(
                        ip=ip, message=f"(ACCESS_TOKEN:{
                            redact(
                                user.Bearer)}) Push token regisztráció elutasítva.", extra={})  # SECURITY FIX: VULN-005

        @app.post("/register")
        # pyright: ignore[reportUnusedFunction]
        def register(user: RegisterTokenRequest, request: Request):
            ip = GetIP(request)
            if user.Bearer:
                atc = AccessTokenCheck(ip=ip, access_token=user.Bearer)()  # SECURITY FIX: VULN-001
                if atc:  # pyright: ignore[reportUnnecessaryComparison]
                    return PushRegister(ip, user)()
                else:
                    raise AuthenticationError(
                        ip=ip, message=f"(ACCESS_TOKEN:{
                            redact(
                                user.Bearer)}) Push token regisztráció elutasítva.", extra={})  # SECURITY FIX: VULN-005
