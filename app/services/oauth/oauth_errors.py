"""OAuth 2.0 szabványos hibaobjektumok (RFC 6749 §4.1.2.1, §5.2).

Az OAuth végpontok NEM a szokásos `{"detail": ...}` FastAPI hibaformátumot használják,
hanem a szabvány `{"error": ..., "error_description": ...}` JSON-t a megfelelő HTTP
státusszal. Ezért saját kivételt vezetünk be, amit a route-ok `JSONResponse`-ra fordítanak.
"""
from __future__ import annotations

# RFC 6749 §5.2 token-hibakódok + §4.1.2.1 authorize-hibakódok.
INVALID_REQUEST = "invalid_request"
INVALID_CLIENT = "invalid_client"
INVALID_GRANT = "invalid_grant"
UNAUTHORIZED_CLIENT = "unauthorized_client"
UNSUPPORTED_GRANT_TYPE = "unsupported_grant_type"
INVALID_SCOPE = "invalid_scope"
ACCESS_DENIED = "access_denied"
UNSUPPORTED_RESPONSE_TYPE = "unsupported_response_type"
SERVER_ERROR = "server_error"
# RFC 8707 §2 — a kért `resource` nem érvényes/nem egyezik a kiadott code/token audience-ével.
INVALID_TARGET = "invalid_target"


class OAuthError(Exception):
    """OAuth szabványos hiba. A route JSON-ná alakítja a megfelelő státusszal/headerekkel."""

    def __init__(self, error: str, description: str = "", status_code: int = 400,
                 headers: dict[str, str] | None = None) -> None:
        super().__init__(f"{error}: {description}")
        self.error = error
        self.description = description
        self.status_code = status_code
        self.headers = headers or {}

    def body(self) -> dict[str, str]:
        payload = {"error": self.error}
        if self.description:
            payload["error_description"] = self.description
        return payload


def invalid_client(description: str = "Client authentication failed.") -> OAuthError:
    # RFC 6749 §5.2: invalid_client -> 401 + WWW-Authenticate.
    return OAuthError(
        INVALID_CLIENT, description, status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="oauth"'})
