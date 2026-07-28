"""OAuth kliens betöltése és validációja (redirect_uri exact-match, grant, scope)."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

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


def load_client(client_id: str) -> LoadedClient | None:
    """Nem visszavont kliens betöltése client_id (UUID) alapján, vagy None."""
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
            is_public=(method == "none" or c.secret is None),
        )


def redirect_uri_registered(client: LoadedClient, redirect_uri: str) -> bool:
    """Pontos string-egyezés a regisztrált redirect URI-k ellen (nincs wildcard)."""
    return redirect_uri in client.redirect_uris


def allowed_grant(client: LoadedClient, grant_type: str) -> bool:
    return grant_type in client.grant_types


def normalize_scopes(requested: list[str], client: LoadedClient) -> list[str]:
    """A kért scope-ok metszete a kliens engedélyezett scope-jaival.

    Ha a kliensnek nincs explicit scope-listája, a kért scope-ok maradnak (a végső
    enforcement a RequiredPermissions token-scope ellenőrzésén dől el — 4. sáv).
    """
    if not client.scopes:
        return requested
    allowed = set(client.scopes)
    return [s for s in requested if s in allowed]
