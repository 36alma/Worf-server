"""POST /oauth/token és /oauth/revoke — OAuth 2.1 token végpontok (application/x-www-form-urlencoded).

Grant-ek: authorization_code, refresh_token. A kliens-hitelesítés HTTP Basic headerrel
vagy form-mezőkkel (client_id/client_secret) történhet; public kliens PKCE-vel;
private_key_jwt kliens RFC 7523 client_assertion-nel (client_id/client_secret helyett).
"""
import base64
import binascii
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, Response

from core import logger
from services.oauth import oauth_errors
from services.oauth.revocation import revoke_token
from services.oauth.token_grant import handle_token_request
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/oauth", tags=["OAuth"])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _basic_auth_client(request: Request) -> tuple[Optional[str], Optional[str]]:
    """Kliens hitelesítő adatok kiolvasása HTTP Basic headerből, ha van."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return None, None
    try:
        decoded = base64.b64decode(header[6:]).decode("utf-8")
    except (binascii.Error, ValueError, UnicodeDecodeError) as e:
        logger.debug(False, {"error_type": type(e).__name__}, "A Basic Authorization header nem dekódolható.")
        return None, None
    if ":" not in decoded:
        return None, None
    client_id, client_secret = decoded.split(":", 1)
    return client_id or None, client_secret or None


class OAuth_Token_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Token_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.post("/token", dependencies=[Depends(rate_limit(120, 60))])
        def token(  # pyright: ignore[reportUnusedFunction]
            request: Request,
            grant_type: str = Form(...),
            code: Optional[str] = Form(None),
            redirect_uri: Optional[str] = Form(None),
            code_verifier: Optional[str] = Form(None),
            refresh_token: Optional[str] = Form(None),
            client_id: Optional[str] = Form(None),
            client_secret: Optional[str] = Form(None),
            client_assertion_type: Optional[str] = Form(None),
            client_assertion: Optional[str] = Form(None),
            scope: Optional[str] = Form(None),
            resource: Optional[str] = Form(None),
            # csak a saját alkalmazásnál (OAUTH_FIRST_PARTY_CLIENT_IDS), authorization_code grantnél
            device_type: Optional[str] = Form(None, max_length=50),
            device_name: Optional[str] = Form(None, max_length=100),
            device_token: Optional[str] = Form(None, max_length=64),
            safe_device: Optional[str] = Form(None, max_length=5),
        ) -> JSONResponse:
            ip = GetIP(request)
            basic_id, basic_secret = _basic_auth_client(request)
            params: dict[str, str | None] = {
                "grant_type": grant_type,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
                "refresh_token": refresh_token,
                # A Basic header elsőbbséget élvez a form-mezőkkel szemben.
                "client_id": basic_id or client_id,
                "client_secret": basic_secret or client_secret,
                "client_assertion_type": client_assertion_type,
                "client_assertion": client_assertion,
                "scope": scope,
                "resource": resource,
                "device_type": device_type,
                "device_name": device_name,
                "device_token": device_token,
                "safe_device": safe_device,
            }
            try:
                result = handle_token_request(ip, params)
            except oauth_errors.OAuthError as exc:
                # Eddig az OAuthError néma volt szerver oldalon — a kliens látta a JSON
                # hibát, de az auth.log-ban semmi nyom nem maradt utána, ami rendkívül
                # megnehezíti a valós klienshibák (pl. resource/redirect_uri mismatch)
                # utólagos diagnosztizálását.
                logger.auth(ip, {"oauth_error": exc.error},
                            "OAuth token kérés elutasítva.")
                return JSONResponse(
                    status_code=exc.status_code, content=exc.body(),
                    headers={**_NO_STORE, **exc.headers})
            return JSONResponse(content=result, headers=_NO_STORE)

        @app.post("/revoke", dependencies=[Depends(rate_limit(120, 60))])
        def revoke(  # pyright: ignore[reportUnusedFunction]
            request: Request,
            token: Optional[str] = Form(None),
            token_type_hint: Optional[str] = Form(None),  # RFC 7009: csak tipp, nem használjuk
            client_id: Optional[str] = Form(None),
            client_secret: Optional[str] = Form(None),
            client_assertion_type: Optional[str] = Form(None),
            client_assertion: Optional[str] = Form(None),
        ) -> Response:
            ip = GetIP(request)
            basic_id, basic_secret = _basic_auth_client(request)
            try:
                revoke_token(ip, {
                    "token": token,
                    "client_id": basic_id or client_id,
                    "client_secret": basic_secret or client_secret,
                    "client_assertion_type": client_assertion_type,
                    "client_assertion": client_assertion,
                })
            except oauth_errors.OAuthError as exc:
                logger.auth(ip, {"oauth_error": exc.error}, "OAuth token visszavonás elutasítva.")
                return JSONResponse(
                    status_code=exc.status_code, content=exc.body(),
                    headers={**_NO_STORE, **exc.headers})
            return Response(status_code=200, headers=_NO_STORE)


oauth_token_route = OAuth_Token_Route()
