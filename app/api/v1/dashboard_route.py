from fastapi import APIRouter, Depends, Request

from core import AuthenticationError
from schemas.IN import DashboardActivity, DashboardSummary
from services.auth.token.access import AccessTokenUserID
from services.dashboard import GetDashboardSummary, ListDashboardActivity
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Dashboard_API:
    """A kezdőlap (dashboard) csoportokon átívelő, user-scope-os végpontjai. Egyik sem kap `group_id`-t, ezért
    a csoport-dekorátor helyett a jogosultságot a lekérdezések érvényesítik (csak azokból a csoportokból jön
    adat, ahol a hívó aktív tag és megvan a szükséges csoportjoga; a többi csendben kimarad, nincs 403)."""

    def __init__(self) -> None:
        self._register_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP nem található", extra={})

    def _register_routes(self) -> None:
        @app.post("/summary", dependencies=[Depends(rate_limit(60, 2))])
        def dashboardsummary(user: DashboardSummary, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return GetDashboardSummary(ip=ip, user_id=user_id)

        @app.post("/activity", dependencies=[Depends(rate_limit(120, 2))])
        def dashboardactivity(user: DashboardActivity, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return ListDashboardActivity(
                ip=ip, user_id=user_id, before=user.before, load_number=user.load_number,
                group_id=user.group_id, types=user.types)


Dashboard_API()
