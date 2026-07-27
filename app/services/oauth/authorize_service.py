"""A /oauth/authorize folyamat üzleti logikája.

Lépések: kérés-validálás + stash (GET) -> hitelesítés (POST) -> (MFA) -> consent ->
authorization code kiadás. Az állapot a Redis authorization-request (request_id).
"""
from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import UUID

from core import config, logger
from services.oauth import client_validation, oauth_errors, pkce, store
from services.oauth.client_validation import LoadedClient


class AuthorizePageError(Exception):
    """Nem lehet a redirect_uri-ra átirányítani (pl. ismeretlen kliens/rossz redirect):
    a felhasználónak hibaoldalt kell mutatni."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AuthorizeRedirectError(Exception):
    """A redirect_uri validált -> a hibát a szabvány szerint oda irányítjuk vissza."""

    def __init__(self, redirect_uri: str, error: str, state: str | None = None,
                 description: str = "") -> None:
        super().__init__(error)
        self.redirect_uri = redirect_uri
        self.error = error
        self.state = state
        self.description = description

    def url(self) -> str:
        return _redirect_with(self.redirect_uri, {
            "error": self.error,
            "error_description": self.description or None,
            "state": self.state,
        })


def _redirect_with(redirect_uri: str, params: dict[str, str | None]) -> str:
    parts = urlparse(redirect_uri)
    query = dict(parse_qsl(parts.query))
    query.update({k: v for k, v in params.items() if v is not None})
    return urlunparse(parts._replace(query=urlencode(query)))


def prepare_authorization_request(
    ip: str, *, response_type: str | None, client_id: str | None,
    redirect_uri: str | None, code_challenge: str | None,
    code_challenge_method: str | None, scope: str | None,
    state: str | None, resource: str | None,
) -> tuple[str, LoadedClient, list[str]]:
    """Validálja az authorize kérést, Redisbe menti, és visszaadja a request_id-t."""
    if not client_id:
        raise AuthorizePageError("Hiányzó client_id paraméter.")
    client = client_validation.load_client(client_id)
    if client is None:
        raise AuthorizePageError("Ismeretlen vagy visszavont kliens.")
    if not redirect_uri or not client_validation.redirect_uri_registered(client, redirect_uri):
        raise AuthorizePageError("Érvénytelen vagy nem regisztrált redirect_uri.")

    # Innentől a redirect_uri megbízható -> a további hibák oda irányítanak vissza.
    if response_type != "code":
        raise AuthorizeRedirectError(
            redirect_uri, oauth_errors.UNSUPPORTED_RESPONSE_TYPE, state,
            "Csak a 'code' response_type támogatott.")
    if not client_validation.allowed_grant(client, "authorization_code"):
        raise AuthorizeRedirectError(
            redirect_uri, oauth_errors.UNAUTHORIZED_CLIENT, state,
            "A kliens nem használhat authorization_code grantet.")
    if (code_challenge_method or "").upper() != pkce.S256:
        raise AuthorizeRedirectError(
            redirect_uri, oauth_errors.INVALID_REQUEST, state,
            "A code_challenge_method=S256 kötelező (PKCE).")
    if not pkce.is_valid_code_challenge(code_challenge or ""):
        raise AuthorizeRedirectError(
            redirect_uri, oauth_errors.INVALID_REQUEST, state,
            "Érvénytelen vagy hiányzó code_challenge.")

    scopes = client_validation.normalize_scopes((scope or "").split(), client)
    data = {
        "response_type": "code",
        "client_id": client.client_id,
        "client_name": client.name,
        "redirect_uri": redirect_uri,
        "code_challenge": code_challenge,
        "scope": scopes,
        "state": state,
        "resource": resource or config.OAUTH_RESOURCE_URI,
        "status": "pending_login",
    }
    request_id = store.create_authorization_request(data)
    return request_id, client, scopes


def get_request(request_id: str) -> dict | None:
    return store.get_authorization_request(request_id)


def mark_authenticated(request_id: str, req: dict, user_id: UUID, mfa_required: bool) -> None:
    req["user_id"] = str(user_id)
    req["status"] = "pending_mfa" if mfa_required else "pending_consent"
    store.update_authorization_request(request_id, req)


def mark_mfa_verified(request_id: str, req: dict) -> None:
    req["status"] = "pending_consent"
    store.update_authorization_request(request_id, req)


def issue_code(ip: str, request_id: str) -> str:
    """Jóváhagyás után authorization code kiadása, a redirect URL visszaadása."""
    req = store.get_authorization_request(request_id)
    if req is None or req.get("status") != "pending_consent" or not req.get("user_id"):
        raise AuthorizePageError("A munkamenet lejárt vagy érvénytelen. Kérlek, kezdd újra.")
    code_data = {
        "client_id": req["client_id"],
        "redirect_uri": req["redirect_uri"],
        "code_challenge": req["code_challenge"],
        "scope": req["scope"],
        "resource": req["resource"],
        "user_id": req["user_id"],
    }
    code = store.create_authorization_code(code_data, config.OAUTH_AUTH_CODE_TTL_SECONDS)
    store.delete_authorization_request(request_id)
    logger.auth(ip, "OAuthCodeIssued",
                e=f"(USER_ID:{req['user_id']}) authorization code kiadva ({req['client_id']}).")
    return _redirect_with(req["redirect_uri"], {"code": code, "state": req.get("state")})


def deny_redirect_url(req: dict) -> str:
    store_state = req.get("state")
    return _redirect_with(req["redirect_uri"], {
        "error": oauth_errors.ACCESS_DENIED, "state": store_state})
