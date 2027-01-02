"""OAuth 2.1 / MCP auto-discovery metaadat-végpontok (RFC 8414 + RFC 9728).

Root-szintű (prefix nélküli) `.well-known` útak, hogy a Claude.ai / Claude Desktop
connector automatikusan felfedezhesse az authorization servert és a resource servert.
A hirdetett endpoint-URL-ek az `OAUTH_ISSUER`-höz (alap: API_URL) igazodnak.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from core import config, logger

app = APIRouter(tags=["OAuth"])


def _base() -> str:
    return config.OAUTH_ISSUER.rstrip("/")


def _authorization_server_metadata() -> dict[str, object]:
    base = _base()
    from services.oauth.scopes import get_supported_scopes
    meta: dict[str, object] = {
        "issuer": config.OAUTH_ISSUER,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "scopes_supported": get_supported_scopes(),
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "none", "client_secret_post", "client_secret_basic", "private_key_jwt"],
        "token_endpoint_auth_signing_alg_values_supported": ["RS256", "ES256"],
        "revocation_endpoint_auth_methods_supported": [
            "none", "client_secret_post", "client_secret_basic", "private_key_jwt"],
    }
    if config.OAUTH_DCR_ENABLED:
        meta["registration_endpoint"] = f"{base}/oauth/register"
    return meta


def _protected_resource_metadata() -> dict[str, object]:
    from services.oauth.scopes import get_supported_scopes
    return {
        "resource": config.OAUTH_RESOURCE_URI,
        "authorization_servers": [config.OAUTH_ISSUER],
        "scopes_supported": get_supported_scopes(),
        "bearer_methods_supported": ["header"],
    }


class OAuth_Metadata_Route:
    def __init__(self) -> None:
        logger.debug(True, {}, "OAuth_Metadata_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.get("/.well-known/oauth-authorization-server")
        def authorization_server_metadata():  # pyright: ignore[reportUnusedFunction]
            return JSONResponse(content=_authorization_server_metadata())

        @app.get("/.well-known/oauth-protected-resource")
        def protected_resource_metadata():  # pyright: ignore[reportUnusedFunction]
            return JSONResponse(content=_protected_resource_metadata())


oauth_metadata_route = OAuth_Metadata_Route()


@app.get("/.well-known/mcp")
def mcp_server_metadata():
    return JSONResponse(content={
        "mcpServers": {
            "worf": {
                "url": f"{_base()}/mcp",
            }
        }
    })
