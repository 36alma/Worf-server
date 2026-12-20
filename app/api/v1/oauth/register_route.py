"""POST /oauth/register — Dynamic Client Registration (RFC 7591).

Rate-limitelt, nyilvános regisztrációs végpont. A kérés teste JSON kliens-metaadat;
siker esetén 201 + a kiadott hitelesítők (public kliensnél secret nélkül).
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from core import logger
from services.oauth import dcr, oauth_errors
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth", tags=["OAuth"])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


class OAuth_Register_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Register_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.post("/register", dependencies=[Depends(rate_limit(10, 60))])
        async def register(request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            try:
                metadata = await request.json()
            except Exception as e:  # noqa: BLE001 - bármilyen nem-JSON body -> invalid_request
                logger.debug(ip, {"error_type": type(e).__name__}, "A regisztrációs kérés teste nem érvényes JSON.")
                return JSONResponse(
                    status_code=400,
                    content={"error": oauth_errors.INVALID_REQUEST,
                             "error_description": "A kérés teste érvényes JSON kell legyen."},
                    headers=_NO_STORE)
            if not isinstance(metadata, dict):
                return JSONResponse(
                    status_code=400,
                    content={"error": oauth_errors.INVALID_REQUEST,
                             "error_description": "A kérés teste JSON objektum kell legyen."},
                    headers=_NO_STORE)
            try:
                result = dcr.register_client(ip, metadata)
            except oauth_errors.OAuthError as exc:
                return JSONResponse(
                    status_code=exc.status_code, content=exc.body(),
                    headers={**_NO_STORE, **exc.headers})
            return JSONResponse(status_code=201, content=result, headers=_NO_STORE)


oauth_register_route = OAuth_Register_Route()
