"""OAuth access + refresh token pár kiadása (a grant-ek közös kimenete)."""
from __future__ import annotations

from uuid import UUID

import uuid6

from core import config
from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate
from services.oauth.client_validation import LoadedClient


def issue_token_pair(ip: str, user_id: UUID, client: LoadedClient, scopes: list[str],
                     audience: str, actor: dict | None = None,
                     family_id: UUID | None = None) -> dict[str, object]:
    """Access (JWT, OAuth claimekkel) + refresh (opaque) pár kiadása.

    `family_id`: friss engedélynél None -> új rotációs family generálódik; refresh
    rotációnál a hívó átadja az örökölt family_id-t.
    """
    scope_str = " ".join(scopes) if scopes else ""
    access = AccessTokenCreate(
        ip=ip, user_id=user_id, db_client_id=client.db_id, return_id=True,
        scopes=scopes or None, audience=audience, client_id=client.client_id,
        actor=actor, ttl_minutes=config.OAUTH_ACCESS_TOKEN_TTL_MINUTES)
    assert isinstance(access, dict)
    access_token_id = access["id"]
    access_token = access["access_token"]
    assert isinstance(access_token_id, UUID) and isinstance(access_token, str)

    if family_id is None:
        family_id = uuid6.uuid7()
    refresh_token = RefreshTokenCreate(
        ip=ip, user_id=user_id, access_token_id=access_token_id,
        family_id=family_id, scopes=scopes or None, client_id=client.db_id)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "Bearer",
        "expires_in": config.OAUTH_ACCESS_TOKEN_TTL_MINUTES * 60,
        "scope": scope_str,
    }
