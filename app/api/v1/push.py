from fastapi import APIRouter, Depends, Request

from schemas.IN import DeactiveTokenRequest, RegisterTokenRequest
from services.auth.token.access import AccessTokenUserID
from services.notifiers.Push import PushDeactive, PushRegister
from services.permissions import RequiredPermissions
from services.security.sessions import current_device_id
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/mobil", tags=["Push"])


class Push_API:
    """A hívó SAJÁT eszközeinek push tokenjei; a felhasználót mindig a Bearer token azonosítja."""

    def __init__(self) -> None:
        self._register_routes()

    def _register_routes(self) -> None:
        @app.post("/register", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def register(user: RegisterTokenRequest, request: Request) -> dict[str, str | int]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return PushRegister(
                ip=ip, user_id=AccessTokenUserID(ip=ip, access_token=user.Bearer), push_token=user.token,
                device_type=user.device_type, device_name=user.device_name,
                device_id=current_device_id(user.Bearer, ip))()

        @app.post("/deactivate", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredPermissions("notification.modify")
        def deactivate(user: DeactiveTokenRequest, request: Request) -> dict[str, str | int]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return PushDeactive(
                ip=ip, user_id=AccessTokenUserID(ip=ip, access_token=user.Bearer), push_token=user.token)()


Push_API()
