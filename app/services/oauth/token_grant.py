"""A `/oauth/token` végpont grant-feldolgozása: authorization_code és refresh_token.

Sikeres esetben token-pár dict; hibánál `OAuthError` (a route JSON-ná fordítja).
"""
from __future__ import annotations

import datetime
import hashlib
from uuid import UUID

from core import config, logger, passwordmanger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from services.auth.token.refresh.family_revocation import revoke_family
from services.oauth import client_assertion, client_validation, device, oauth_errors, pkce, store
from services.oauth.client_validation import LoadedClient
from services.oauth.issue import issue_token_pair
from services.oauth.resource import normalize_resource


def handle_token_request(ip: str, params: dict[str, str | None]) -> dict[str, object]:
    grant_type = (params.get("grant_type") or "").strip()
    if grant_type == "authorization_code":
        return _authorization_code_grant(ip, params)
    if grant_type == "refresh_token":
        return _refresh_token_grant(ip, params)
    raise oauth_errors.OAuthError(
        oauth_errors.UNSUPPORTED_GRANT_TYPE, f"Nem támogatott grant_type: {grant_type!r}")


def load_and_auth_client(params: dict[str, str | None]) -> LoadedClient:
    # RFC 7523 client_assertion (private_key_jwt) — alternatíva a client_id+secret
    # párossal szemben; ha jelen van, ez dönt a kliens-hitelesítésről.
    assertion = params.get("client_assertion")
    if assertion:
        assertion_type = params.get("client_assertion_type")
        if assertion_type != client_assertion.JWT_BEARER_ASSERTION_TYPE:
            raise oauth_errors.OAuthError(
                oauth_errors.INVALID_REQUEST, "Ismeretlen client_assertion_type.")
        return client_assertion.verify_client_assertion(assertion)

    client_id = params.get("client_id")
    client_secret = params.get("client_secret")
    if not client_id:
        raise oauth_errors.invalid_client(
            "Hiányzó kliens-hitelesítés (client_id/client_secret vagy client_assertion szükséges).")
    client = client_validation.load_client(client_id)
    if client is None:
        raise oauth_errors.invalid_client("Ismeretlen kliens.")
    # Public kliens: nincs secret, a PKCE hitelesít. Confidential: secret ellenőrzés.
    if not client.is_public:
        if (not client_secret or not client.secret_hash
                or not passwordmanger.Check(client.secret_hash, client_secret)):
            raise oauth_errors.invalid_client()
    return client


def _authorization_code_grant(ip: str, params: dict[str, str | None]) -> dict[str, object]:
    code = params.get("code")
    redirect_uri = params.get("redirect_uri")
    code_verifier = params.get("code_verifier")
    if not (code and redirect_uri and code_verifier):
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_REQUEST,
            "Hiányzó kötelező paraméter (code, redirect_uri, code_verifier).")

    client = load_and_auth_client(params)

    # SECURITY: a kód egyszer használatos (atomikus GETDEL).
    stored = store.consume_authorization_code(code)
    if stored is None:
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_GRANT, "Érvénytelen vagy lejárt authorization code.")
    if stored.get("client_id") != client.client_id:
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_GRANT, "A kód nem ehhez a klienshez tartozik.")
    if stored.get("redirect_uri") != redirect_uri:
        raise oauth_errors.OAuthError(oauth_errors.INVALID_GRANT, "A redirect_uri nem egyezik.")
    if not pkce.verify_s256(code_verifier, stored.get("code_challenge", "")):
        raise oauth_errors.OAuthError(oauth_errors.INVALID_GRANT, "PKCE ellenőrzés sikertelen.")

    scopes = list(stored.get("scope") or [])
    audience = stored.get("resource") or config.OAUTH_RESOURCE_URI
    # RFC 8707: ha a token kérés is küld `resource`-t, annak egyeznie kell az authorize
    # kérésben rögzítettel — a kliens nem térítheti el utólag a kiadott token audience-ét.
    # normalize_resource: lásd services/oauth/resource.py — trailing slash ne okozzon
    # hamis mismatchet ugyanarra a resource-ra.
    requested_resource_raw = params.get("resource")
    requested_resource = normalize_resource(requested_resource_raw) if requested_resource_raw else None
    if requested_resource and requested_resource != audience:
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_TARGET,
            "A resource paraméter nem egyezik az engedélyezési kérésben szereplővel.")
    user_id = UUID(str(stored["user_id"]))
    logger.auth(ip, {"event": "OAuthTokenIssued", "user_id": str(user_id), "client_id": str(client.client_id)}, "authorization_code beváltva.")
    if client_validation.is_first_party(client.client_id):
        return _issue_to_own_app(ip, user_id, client, scopes, audience, params)
    return issue_token_pair(ip=ip, user_id=user_id, client=client,
                            scopes=scopes, audience=audience)


def _issue_to_own_app(ip: str, user_id: UUID, client: LoadedClient, scopes: list[str], audience: str,
                      params: dict[str, str | None]) -> dict[str, object]:
    """A saját alkalmazás belépése: a munkamenet eszközhöz kötődik, és a felhasználó értesítést kap."""
    info = device.DeviceInfo(
        type=(params.get("device_type") or "").strip() or "unknown",
        name=(params.get("device_name") or "").strip() or None,
        token=params.get("device_token"),
        safe=(params.get("safe_device") or "").lower() == "true")
    registered = device.register(user_id, info)
    result = issue_token_pair(ip=ip, user_id=user_id, client=client, scopes=scopes,
                              audience=audience, device_id=registered.device_id)
    if registered.token:
        result["device_token"] = registered.token
    device.notify(ip, user_id, info.type, registered.new, str(result["access_token"]))
    return result


def _narrow_refresh_scope(params: dict[str, str | None], granted_scopes: list[str]) -> list[str]:
    """RFC 6749 §6: a kliens a refresh kérésben a scope-ot csak SZŰKÍTHETI, nem bővítheti."""
    requested_scope_str = params.get("scope")
    if not requested_scope_str:
        return granted_scopes
    requested_scopes = [s for s in requested_scope_str.split() if s]
    if any(s not in granted_scopes for s in requested_scopes):
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_SCOPE,
            "A kért scope szélesebb, mint az eredetileg engedélyezett.")
    return requested_scopes


def _retire_access(access_id: UUID) -> UUID | None:
    """A rotált access token visszavonása (best-effort cleanup); az eszközkötését adja vissza, hogy
    az új token örökölje."""
    with SessionLocal() as Session:
        acc = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
            oauth_access_tokens_model.OAuthAccessToken.id == access_id).with_for_update().first()
        if acc is None:
            return None
        device_id: UUID | None = acc.device_id
        if not acc.revoked:
            acc.revoked = True
            Session.commit()
    return device_id


def _refresh_token_grant(ip: str, params: dict[str, str | None]) -> dict[str, object]:
    refresh_token = params.get("refresh_token")
    if not refresh_token:
        raise oauth_errors.OAuthError(oauth_errors.INVALID_REQUEST, "Hiányzó refresh_token.")
    # RFC 8707: a refresh tokenhez nincs perzisztált per-code resource, de a Worf jelenleg
    # egyetlen resource servert (önmagát) szolgál ki, így a kért `resource` — ha van —
    # csak azzal egyezhet.
    requested_resource_raw = params.get("resource")
    requested_resource = normalize_resource(requested_resource_raw) if requested_resource_raw else None
    if requested_resource and requested_resource not in config.OAUTH_VALID_RESOURCES:
        raise oauth_errors.OAuthError(oauth_errors.INVALID_TARGET, "Ismeretlen resource.")

    client = load_and_auth_client(params)

    token_id = hashlib.sha512(refresh_token.encode()).hexdigest()
    now = datetime.datetime.now(config.Timezone_OBJ)
    reused = False
    reuse_family_id: UUID | None = None
    reuse_user_id: UUID | None = None
    user_id: UUID | None = None
    old_access_id: UUID | None = None
    family_id: UUID | None = None
    scopes: list[str] = []
    # SECURITY: atomikus igénylés FOR UPDATE sorzárral (rotation race elleni védelem).
    with SessionLocal() as Session:
        row = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
            oauth_refresh_tokens_model.OAuthRefreshToken.id == token_id).with_for_update().first()
        if row is None:
            raise oauth_errors.OAuthError(
                oauth_errors.INVALID_GRANT, "Érvénytelen refresh token.")
        if row.session_ended_at is not None:
            raise oauth_errors.OAuthError(oauth_errors.INVALID_GRANT, "A refresh token visszavont.")
        if row.revoked:
            # Már rotált (visszavont) token újbóli bemutatása = reuse. A family-visszavonást
            # a sorzár feloldása UTÁN végezzük (elkerülve az önmagára záródó deadlockot).
            reused = True
            reuse_family_id = row.family_id
            reuse_user_id = row.user_id
        else:
            if row.expires_at <= now:
                raise oauth_errors.OAuthError(
                    oauth_errors.INVALID_GRANT, "A refresh token lejárt.")
            # SECURITY: refresh token client binding — a tokent kiadó kliensnek egyeznie
            # kell a jelenleg hitelesített klienssel, különben egy másik (akár legitim,
            # saját hitelesítő adataival rendelkező) kliens beválthatna egy tőle idegen
            # (pl. ellopott) refresh tokent. A sorzár feloldása ELŐTT ellenőrizzük, hogy
            # az elutasított kérés ne vonja vissza a jogos tokent (side-effect DoS).
            if row.client_id != client.db_id:
                raise oauth_errors.OAuthError(
                    oauth_errors.INVALID_GRANT,
                    "A refresh token nem ehhez a klienshez tartozik.")
            # A sorzár feloldása/commit ELŐTT szűkítjük a scope-ot (ugyanaz a side-effect
            # DoS elleni indok, mint a client-binding ellenőrzésnél fentebb).
            scopes = _narrow_refresh_scope(params, list(row.scopes or []))
            user_id = row.user_id
            old_access_id = row.access_token_id
            family_id = row.family_id
            row.revoked = True
            row.rotated_at = now
            Session.commit()

    if reused:
        assert reuse_user_id is not None
        logger.auth(ip, {"event": "OAuthRefreshReuse"}, "Rotált refresh token újrafelhasználva.")
        revoke_family(ip, reuse_family_id, reuse_user_id, token_id)
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_GRANT, "A refresh token visszavont.")

    assert user_id is not None and old_access_id is not None

    device_id = _retire_access(old_access_id)
    device.touch(device_id)

    logger.auth(ip, {"event": "OAuthTokenRefreshed", "user_id": str(user_id), "client_id": str(client.client_id)}, "refresh_token rotálva.")
    # `requested_resource` itt már validált (config.OAUTH_VALID_RESOURCES) — ha a kliens
    # explicit kérte (pl. a /mcp-t), az új access tokennek is azt az audience-t kell kapnia,
    # különben a rotált token audience-e csendben visszaesne a gyökér resource-ra.
    return issue_token_pair(ip=ip, user_id=user_id, client=client, scopes=scopes,
                            audience=requested_resource or config.OAUTH_RESOURCE_URI,
                            family_id=family_id, device_id=device_id)
