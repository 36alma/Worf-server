"""OAuth access + refresh token pár kiadása (a grant-ek közös kimenete)."""
from __future__ import annotations

from uuid import UUID

import uuid6

from core import config
from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate
from services.oauth.cimd import is_cimd_client_id
from services.oauth.client_validation import LoadedClient


def issue_token_pair(ip: str, user_id: UUID, client: LoadedClient, scopes: list[str],
                     audience: str, actor: dict | None = None,
                     family_id: UUID | None = None, device_id: UUID | None = None) -> dict[str, object]:
    """Access (JWT, OAuth claimekkel) + refresh (opaque) pár kiadása.

    `family_id`: friss engedélynél None -> új rotációs family generálódik; refresh
    rotációnál a hívó átadja az örökölt family_id-t.
    """
    scope_str = " ".join(scopes) if scopes else ""
    # CIMD (docs/oauth_cimd_migration_terv_hu.md) kliensnek nincs oauth_clients sora ->
    # db_client_id helyett cimd_client_id (a client_id URL) kerül az access tokenre.
    is_cimd = is_cimd_client_id(client.client_id)
    access = AccessTokenCreate(
        ip=ip, user_id=user_id,
        db_client_id=None if is_cimd else client.db_id,
        cimd_client_id=client.client_id if is_cimd else None,
        return_id=True, scopes=scopes or None, audience=audience, client_id=client.client_id,
        actor=actor, ttl_minutes=config.OAUTH_ACCESS_TOKEN_TTL_MINUTES, device_id=device_id)
    assert isinstance(access, dict)
    access_token_id = access["id"]
    access_token = access["access_token"]
    assert isinstance(access_token_id, UUID) and isinstance(access_token, str)

    result: dict[str, object] = {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": config.OAUTH_ACCESS_TOKEN_TTL_MINUTES * 60,
        "scope": scope_str,
    }

    # SECURITY/spec: refresh tokent (tartós, offline hozzáférést) csak akkor adunk ki,
    # ha a kliens explicit kérte az `offline_access` scope-ot — egy hosszú élettartamú,
    # rotálható hitelesítő adat kiadása enélkül szükségtelen kockázat (OAuth best practice).
    if "offline_access" in scopes:
        if family_id is None:
            family_id = uuid6.uuid7()
        result["refresh_token"] = RefreshTokenCreate(
            ip=ip, user_id=user_id, access_token_id=access_token_id,
            family_id=family_id, scopes=scopes or None, client_id=client.db_id)

    return result
