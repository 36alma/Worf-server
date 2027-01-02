"""A /oauth/authorize folyamat üzleti logikája.

Lépések: kérés-validálás + stash (GET) -> hitelesítés (POST) -> (MFA) -> consent ->
authorization code kiadás. Az állapot a Redis authorization-request (request_id).
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from typing import Any, cast
from uuid import UUID

from core import config, logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, permission_model, role_permission_model
from services.oauth import cimd, client_validation, oauth_errors, pkce, store
from services.oauth.client_validation import LoadedClient
from services.oauth.resource import normalize_resource
from services.security import account_notices
from services.permissions.utils.getuserroleid import GetUserRoleID

# OIDC-szerű "pszeudo" scope-ok: nem a `permissions` táblából jönnek, ezért a user
# szerepkör-jogosultságai alapján nem szűrhetők/nem is kell -> mindig átmennek.
_PSEUDO_SCOPES = {"openid", "profile", "email", "offline_access", "read", "write"}


def _user_granted_scopes(ip: str, user_id: UUID) -> set[str]:
    """A user szerepköréhez ténylegesen hozzárendelt permission-nevek (+ pszeudo scope-ok).

    Erre azért van szükség, mert a `/oauth/authorize` GET hívásakor (amikor a kért
    scope-lista a kliens `scopes`-jához normalizálódik) még nem ismert a user (a login
    csak utána történik) -> a scope ott nem szűrhető a user tényleges jogaira. Login után,
    a consent képernyő megjelenítése előtt itt pótoljuk ezt, hogy a felhasználónak
    jóváhagyásra felkínált (és végül a tokenre kerülő) scope sose tartalmazzon olyan
    permission-t, amihez a szerepköre szerint nincs is joga.
    """
    role_id = GetUserRoleID(ip=ip, user_id=user_id)
    with SessionLocal() as db:
        rows = db.query(permission_model.Permission.name).join(
            role_permission_model.RolePermission,
            role_permission_model.RolePermission.permission_id == permission_model.Permission.id,
        ).filter(role_permission_model.RolePermission.role_id == role_id).all()
        return {r[0] for r in rows} | _PSEUDO_SCOPES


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
            # RFC 9207: az AS azonosítója minden authorization response-ban (siker ÉS hiba
            # esetén is) szerepeljen, hogy a kliens mix-up/confused-deputy támadás ellen
            # ellenőrizhesse, valóban az elvárt authorization servertől jött-e a válasz.
            "iss": config.OAUTH_ISSUER,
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
        logger.auth(ip, {"event": "OAuthAuthorizeRejected"}, "Hiányzó client_id paraméter.")
        raise AuthorizePageError("Hiányzó client_id paraméter.")
    client = client_validation.load_client(client_id)
    if client is None:
        logger.auth(ip, {"event": "OAuthAuthorizeRejected", "client_id": str(client_id)},
                    "Ismeretlen vagy visszavont kliens.")
        raise AuthorizePageError("Ismeretlen vagy visszavont kliens.")
    if not redirect_uri or not client_validation.redirect_uri_registered(client, redirect_uri):
        logger.auth(ip, {"event": "OAuthAuthorizeRejected", "client_id": str(client_id), "redirect_uri": str(redirect_uri), "redirect_uris": str(client.redirect_uris)},
                    "Érvénytelen vagy nem regisztrált redirect_uri.")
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
        "resource": normalize_resource(resource) if resource else config.OAUTH_RESOURCE_URI,
        "status": "pending_login",
    }
    request_id = store.create_authorization_request(data)
    return request_id, client, scopes


def get_request(request_id: str) -> dict[str, Any] | None:
    return store.get_authorization_request(request_id)


def refresh_request(request_id: str, req: dict[str, Any]) -> None:
    """A pending kérés élettartamának megújítása változtatás nélkül."""
    store.update_authorization_request(request_id, req)


def mark_authenticated(ip: str, request_id: str, req: dict[str, Any], user_id: UUID, mfa_required: bool) -> None:
    req["user_id"] = str(user_id)
    granted = _user_granted_scopes(ip, user_id)
    # Az eredetileg kért scope megmarad: újabb hitelesítés (akár másik fiókkal) abból szűr.
    requested = req.setdefault("requested_scope", req.get("scope", []))
    req["scope"] = [s for s in requested if s in granted]
    req["status"] = "pending_mfa" if mfa_required else "pending_consent"
    store.update_authorization_request(request_id, req)


def restart_login(request_id: str, req: dict[str, Any]) -> None:
    """A 2FA lépésről vissza a bejelentkezéshez: a jelszóval azonosított fiók elfelejtődik."""
    req.pop("user_id", None)
    req.pop("mfa_type", None)
    req["scope"] = req.get("requested_scope", req.get("scope", []))
    req["status"] = "pending_login"
    store.update_authorization_request(request_id, req)


def mark_mfa_verified(request_id: str, req: dict[str, Any]) -> None:
    req["status"] = "pending_consent"
    store.update_authorization_request(request_id, req)


def _notify_new_application(ip: str, raw_user_id: str, client_id: str) -> None:
    """Először engedélyezett kliensről a felhasználó értesítést kap (audit terv 7.1)."""
    try:
        user_id = UUID(raw_user_id)
        Access = oauth_access_tokens_model.OAuthAccessToken
        # CIMD kliensnek nincs oauth_clients sora: a tokenjei az URL-t tárolják (a db_id szintetikus)
        if cimd.is_cimd_client_id(client_id):
            same = Access.cimd_client_id == client_id
        else:
            client = client_validation.load_client(client_id)
            if client is None:
                return
            same = Access.client_id == client.db_id
        with SessionLocal() as db:
            known = db.query(Access.id).filter(Access.user_id == user_id, same).first() is not None
        if not known:
            account_notices.send(ip, user_id, account_notices.NEW_APPLICATION)
    except Exception as exc:  # noqa: BLE001 - az értesítés nem akadályozhatja az engedélyezést
        logger.error(ip, {"event": "NewApplicationNoticeFailed", "error_type": type(exc).__name__},
                     "Az új alkalmazásról szóló értesítés nem küldhető el.")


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
    if config.AUDIT_ENABLED:
        user_id = UUID(str(cast(object, req["user_id"])))
        audit.record_now(AuditAction.OAUTH_CONSENT_GRANTED, actor=user_id, target=user_id,
                         client_id=str(cast(object, req["client_id"])))
    if not client_validation.is_first_party(str(cast(object, req["client_id"]))):
        _notify_new_application(ip, str(cast(object, req["user_id"])), str(cast(object, req["client_id"])))
    code = store.create_authorization_code(code_data, config.OAUTH_AUTH_CODE_TTL_SECONDS)
    store.delete_authorization_request(request_id)
    logger.auth(ip, {"event": "OAuthCodeIssued", "user_id": str(req['user_id']), "client_id": str(req['client_id'])}, "authorization code kiadva.")
    # RFC 9207: `iss` a sikeres redirectben is kötelező (lásd AuthorizeRedirectError.url()).
    return _redirect_with(req["redirect_uri"], {
        "code": code, "state": req.get("state"), "iss": config.OAUTH_ISSUER})


def deny_redirect_url(req: dict[str, Any]) -> str:
    store_state = req.get("state")
    return _redirect_with(req["redirect_uri"], {
        "error": oauth_errors.ACCESS_DENIED, "state": store_state,
        "iss": config.OAUTH_ISSUER})
