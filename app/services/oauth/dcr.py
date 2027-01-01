"""Dynamic Client Registration (RFC 7591) — POST /oauth/register szolgáltatás.

Egy új OAuth-klienst hoz létre a kliens által küldött metaadatokból. A redirect
URI-kat szigorúan validáljuk (abszolút, fragment nélkül, https vagy loopback-http),
public kliensnél nincs secret, confidential kliensnél egyszer visszaadott plaintext
secret + Argon2 hash tárolás. A válasz az RFC 7591 §3.2.1 formátumát követi.
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
from datetime import datetime
from urllib.parse import urlsplit

import uuid6

from core import config, logger, passwordmanger
from db.session import SessionLocal
from models import oauthclient_model
from services.oauth import oauth_errors
from services.oauth.scopes import get_supported_scopes

# RFC 7591 §3.2.2 hibakódok.
INVALID_REDIRECT_URI = "invalid_redirect_uri"
INVALID_CLIENT_METADATA = "invalid_client_metadata"

_AUTH_METHODS = ("none", "client_secret_post", "client_secret_basic", "private_key_jwt")
_GRANT_TYPES = ("authorization_code", "refresh_token")
_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
_JWK_KEY_TYPES = ("RSA", "EC")  # "oct" (szimmetrikus) explicit tiltva: publikus JWKS-be nem való.


def _metadata_error(description: str) -> oauth_errors.OAuthError:
    return oauth_errors.OAuthError(INVALID_CLIENT_METADATA, description, status_code=400)


def _redirect_error(description: str) -> oauth_errors.OAuthError:
    return oauth_errors.OAuthError(INVALID_REDIRECT_URI, description, status_code=400)


def _validate_redirect_uris(value: object) -> list[str]:
    """A redirect_uris kötelező, nem üres string-lista; minden elem abszolút URI,
    fragment nélkül; https bárhol, http csak loopback hoston (OAuth 2.1 §2.3.1)."""
    if not isinstance(value, list) or not value:
        raise _redirect_error("A redirect_uris megadása kötelező (nem üres tömb).")
    uris: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise _redirect_error("A redirect_uris minden eleme nem üres string kell legyen.")
        parts = urlsplit(item)
        if not parts.scheme or not parts.netloc:
            raise _redirect_error(f"A redirect_uri nem abszolút: {item!r}")
        if parts.fragment:
            raise _redirect_error(f"A redirect_uri nem tartalmazhat fragmentet: {item!r}")
        if parts.scheme == "https":
            pass
        elif parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS:
            pass
        else:
            raise _redirect_error(
                f"A redirect_uri csak https vagy loopback-http lehet: {item!r}")
        uris.append(item)
    return uris


def _validate_auth_method(value: object) -> str:
    if value is None:
        return "client_secret_basic"  # RFC 7591 default
    if not isinstance(value, str) or value not in _AUTH_METHODS:
        raise _metadata_error(
            f"A token_endpoint_auth_method csak ezek egyike lehet: {', '.join(_AUTH_METHODS)}.")
    return value


def _validate_grant_types(value: object) -> list[str]:
    if value is None:
        return ["authorization_code"]
    if not isinstance(value, list) or not value:
        raise _metadata_error("A grant_types nem üres tömb kell legyen.")
    for g in value:
        if g not in _GRANT_TYPES:
            raise _metadata_error(
                f"Nem támogatott grant_type: {g!r} (támogatott: {', '.join(_GRANT_TYPES)}).")
    if "authorization_code" not in value:
        raise _metadata_error("A grant_types tartalmaznia kell az 'authorization_code'-ot.")
    return list(dict.fromkeys(value))  # de-dup, sorrend megtartva


def _validate_jwks(value: object) -> dict[str, object]:
    """`private_key_jwt` klienshez kötelező, inline JWK Set: {"keys": [...]}."""
    if not isinstance(value, dict) or not isinstance(value.get("keys"), list) or not value["keys"]:
        raise _metadata_error(
            "A private_key_jwt auth_method-hoz kötelező a jwks (nem üres JWK Set).")
    for key in value["keys"]:
        if not isinstance(key, dict):
            raise _metadata_error("A jwks.keys minden eleme JWK objektum kell legyen.")
        if key.get("kty") not in _JWK_KEY_TYPES:
            raise _metadata_error(
                f"A JWK kty csak ezek egyike lehet: {', '.join(_JWK_KEY_TYPES)}.")
        if not isinstance(key.get("kid"), str) or not key["kid"]:
            raise _metadata_error("Minden JWK-nak nem üres kid mezővel kell rendelkeznie.")
    return value


def _validate_scopes(value: object) -> list[str]:
    """A `scope` egy space-elválasztott string; a támogatott (permission) scope-okra szűrjük."""
    if value is None or value == "":
        return []
    if not isinstance(value, str):
        raise _metadata_error("A scope space-elválasztott string kell legyen.")
    supported = set(get_supported_scopes())
    requested = [s for s in value.split() if s]
    if not supported:
        return requested
    return [s for s in requested if s in supported]


def register_client(ip: str, metadata: dict[str, object]) -> dict[str, object]:
    """Új OAuth-kliens dinamikus regisztrálása (RFC 7591). A visszaadott dict a HTTP 201
    válasz teste; confidential kliensnél a `client_secret` csak itt, egyszer jelenik meg."""
    redirect_uris = _validate_redirect_uris(metadata.get("redirect_uris"))
    auth_method = _validate_auth_method(metadata.get("token_endpoint_auth_method"))
    grant_types = _validate_grant_types(metadata.get("grant_types"))
    scopes = _validate_scopes(metadata.get("scope"))

    name_raw = metadata.get("client_name")
    name = name_raw if isinstance(name_raw, str) and name_raw.strip() else "Dynamically Registered Client"

    is_public = auth_method == "none"
    is_jwt_auth = auth_method == "private_key_jwt"
    client_id = uuid6.uuid7()
    issued_at = datetime.now(config.Timezone_OBJ)
    secret_plain: str | None = None
    secret_hash: str | None = None
    jwks: dict[str, object] | None = None
    if is_jwt_auth:
        jwks = _validate_jwks(metadata.get("jwks"))
    elif not is_public:
        secret_plain = passwordmanger.GenerateToken()
        secret_hash = passwordmanger.Hasher(secret_plain)

    row = oauthclient_model.OAuthClient(
        name=name,
        client_id=client_id,
        secret=secret_hash,
        redirect=redirect_uris[0],  # a régi, NOT NULL egyértékű mező (back-compat)
        redirect_uris=redirect_uris,
        grant_types=grant_types,
        scopes=scopes,
        token_endpoint_auth_method=auth_method,
        client_type="public" if is_public else "confidential",
        client_id_issued_at=issued_at,
        jwks=jwks,
    )
    with SessionLocal() as db:
        db.add(row)
        if config.AUDIT_ENABLED:
            db.flush()  # a sor azonosítója
            audit.record(db, AuditAction.OAUTH_CLIENT_REGISTERED, target_type="oauth_client", target_id=row.id,
                         client_id=str(client_id))
        db.commit()

    logger.auth(ip, {"event": "OAuthDCR", "public": is_public, "client_id": str(client_id)},
                "Új OAuth kliens regisztrálva.")

    response: dict[str, object] = {
        "client_id": str(client_id),
        "client_id_issued_at": int(issued_at.timestamp()),
        "token_endpoint_auth_method": auth_method,
        "grant_types": grant_types,
        "response_types": ["code"],
        "redirect_uris": redirect_uris,
        "client_name": name,
    }
    if scopes:
        response["scope"] = " ".join(scopes)
    if secret_plain is not None:
        response["client_secret"] = secret_plain
        response["client_secret_expires_at"] = 0  # 0 = soha nem jár le
    if jwks is not None:
        response["jwks"] = jwks
    return response
