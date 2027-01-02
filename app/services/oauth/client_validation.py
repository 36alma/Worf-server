"""OAuth kliens betöltése és validációja (redirect_uri exact-match, grant, scope)."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from core import config
from db.session import SessionLocal
from models import oauthclient_model


@dataclass
class LoadedClient:
    """A session lezárása után is biztonságosan használható kliens-pillanatkép."""
    db_id: UUID
    client_id: str
    name: str
    secret_hash: str | None
    redirect_uris: list[str]
    grant_types: list[str]
    scopes: list[str]
    token_endpoint_auth_method: str
    is_public: bool
    jwks: dict | None = None


def load_client(client_id: str) -> LoadedClient | None:
    """Nem visszavont kliens betöltése client_id alapján — UUID (DCR/kézi regisztráció)
    vagy https URL (CIMD, ld. docs/oauth_cimd_migration_terv_hu.md — alapból KIKAPCSOLVA,
    `config.OAUTH_CIMD_ENABLED`) —, vagy None.

    A `cimd` modul lusta (függvényen belüli) importja tudatos: a `services.oauth.cimd`
    ebből a modulból importálja a `LoadedClient`-et, így egy modulszintű import itt
    körkörös importot okozna.
    """
    from services.oauth import cimd
    if cimd.is_cimd_client_id(client_id):
        return cimd.fetch_client_metadata(client_id)
    return _load_registered_client(client_id)


def _load_registered_client(client_id: str) -> LoadedClient | None:
    try:
        cid = UUID(str(client_id))
    except (ValueError, TypeError):
        return None
    with SessionLocal() as Session:
        c = Session.query(oauthclient_model.OAuthClient).filter(
            oauthclient_model.OAuthClient.client_id == cid,
            ~oauthclient_model.OAuthClient.revoked).first()
        if c is None:
            return None
        # A regisztrált redirect URI-k: az új listamező + a régi egyértékű mező (back-compat).
        uris: list[str] = list(c.redirect_uris or [])
        if c.redirect and c.redirect not in uris:
            uris.append(c.redirect)
        method = c.token_endpoint_auth_method or (
            "none" if c.secret is None else "client_secret_post")
        return LoadedClient(
            db_id=c.id,
            client_id=str(c.client_id),
            name=c.name,
            secret_hash=c.secret,
            redirect_uris=uris,
            grant_types=list(c.grant_types or ["authorization_code", "refresh_token"]),
            scopes=list(c.scopes or []),
            token_endpoint_auth_method=method,
            # SECURITY: a "public" kliens kizárólag token_endpoint_auth_method="none" —
            # a secret hiánya önmagában NEM teszi publikussá a klienst (pl. private_key_jwt
            # kliensnek sincs secretje, de a JWT-aláírás továbbra is erős hitelesítés).
            is_public=(method == "none"),
            jwks=c.jwks,
        )


def redirect_uri_registered(client: LoadedClient, redirect_uri: str) -> bool:
    """Pontos string-egyezés a regisztrált redirect URI-k ellen (nincs wildcard)."""
    return redirect_uri in client.redirect_uris


def allowed_grant(client: LoadedClient, grant_type: str) -> bool:
    return grant_type in client.grant_types


def is_first_party(client_id: str) -> bool:
    """Saját alkalmazás-e (`OAUTH_FIRST_PARTY_CLIENT_IDS`)."""
    return client_id in config.OAUTH_FIRST_PARTY_CLIENT_IDS


def normalize_scopes(requested: list[str], client: LoadedClient) -> list[str]:
    """A kért scope-ok metszete a kliens engedélyezett scope-jaival.

    Ha a kliensnek nincs explicit scope-listája, a kért scope-ok maradnak (a végső
    enforcement a RequiredPermissions token-scope ellenőrzésén dől el — 4. sáv).
    """
    if not client.scopes:
        return requested
    allowed = set(client.scopes)
    return [s for s in requested if s in allowed]
