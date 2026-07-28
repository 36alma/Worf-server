"""A `/oauth/token` végpont grant-feldolgozása: authorization_code és refresh_token.

Sikeres esetben token-pár dict; hibánál `OAuthError` (a route JSON-ná fordítja).
"""
from __future__ import annotations

import datetime
import hashlib
from uuid import UUID

from core import config, logger, passwordmanger
from core.logger import redact
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from services.auth.token.refresh.family_revocation import revoke_family
from services.oauth import client_validation, oauth_errors, pkce, store
from services.oauth.client_validation import LoadedClient
from services.oauth.issue import issue_token_pair


def handle_token_request(ip: str, params: dict[str, str | None]) -> dict[str, object]:
    grant_type = (params.get("grant_type") or "").strip()
    if grant_type == "authorization_code":
        return _authorization_code_grant(ip, params)
    if grant_type == "refresh_token":
        return _refresh_token_grant(ip, params)
    raise oauth_errors.OAuthError(
        oauth_errors.UNSUPPORTED_GRANT_TYPE, f"Nem támogatott grant_type: {grant_type!r}")


def _load_and_auth_client(params: dict[str, str | None]) -> LoadedClient:
    client_id = params.get("client_id")
    client_secret = params.get("client_secret")
    if not client_id:
        raise oauth_errors.invalid_client("Hiányzó client_id.")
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

    client = _load_and_auth_client(params)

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
    user_id = UUID(str(stored["user_id"]))
    logger.auth(ip, "OAuthTokenIssued",
                e=f"(USER_ID:{user_id}) authorization_code beváltva ({client.client_id}).")
    return issue_token_pair(ip=ip, user_id=user_id, client=client,
                            scopes=scopes, audience=audience)


def _refresh_token_grant(ip: str, params: dict[str, str | None]) -> dict[str, object]:
    refresh_token = params.get("refresh_token")
    if not refresh_token:
        raise oauth_errors.OAuthError(oauth_errors.INVALID_REQUEST, "Hiányzó refresh_token.")

    client = _load_and_auth_client(params)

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
            user_id = row.user_id
            old_access_id = row.access_token_id
            family_id = row.family_id
            scopes = list(row.scopes or [])
            row.revoked = True
            row.rotated_at = now
            Session.commit()

    if reused:
        assert reuse_user_id is not None
        logger.auth(ip, "OAuthRefreshReuse",
                    e=f"(REFRESH_TOKEN:{redact(refresh_token)}) rotált token reuse.")
        revoke_family(ip, reuse_family_id, reuse_user_id, token_id)
        raise oauth_errors.OAuthError(
            oauth_errors.INVALID_GRANT, "A refresh token visszavont.")

    assert user_id is not None and old_access_id is not None
    # A régi access token visszavonása (best-effort cleanup).
    with SessionLocal() as Session:
        acc = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
            oauth_access_tokens_model.OAuthAccessToken.id == old_access_id).with_for_update().first()
        if acc is not None and not acc.revoked:
            acc.revoked = True
            Session.commit()

    logger.auth(ip, "OAuthTokenRefreshed",
                e=f"(USER_ID:{user_id}) refresh_token rotálva ({client.client_id}).")
    return issue_token_pair(ip=ip, user_id=user_id, client=client, scopes=scopes,
                            audience=config.OAUTH_RESOURCE_URI, family_id=family_id)
