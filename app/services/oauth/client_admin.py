"""OAuth kliens admin-lifecycle: listázás, kézi visszavonás, és az inaktív
(sosem használt) DCR-regisztrációk automatikus takarítása.

Enélkül a `/oauth/register` (RFC 7591, rate-limitelt, de hitelesítés nélküli publikus
végpont) korlátlanul növelheti az `oauth_clients` táblát — sem admin láthatóság, sem
takarítás nem volt rá korábban.
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from uuid import UUID

from core import config, logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model, oauthclient_model


def _client_summary(c: oauthclient_model.OAuthClient) -> dict[str, object]:
    return {
        "client_id": str(c.client_id),
        "name": c.name,
        "client_type": c.client_type,
        "token_endpoint_auth_method": c.token_endpoint_auth_method,
        "grant_types": c.grant_types or [],
        "scopes": c.scopes or [],
        "redirect_uris": c.redirect_uris or ([c.redirect] if c.redirect else []),
        "revoked": c.revoked,
        "is_dynamically_registered": c.client_id_issued_at is not None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "client_id_issued_at": (
            int(c.client_id_issued_at.timestamp()) if c.client_id_issued_at else None),
    }


def list_clients(
    offset: int = 0, limit: int = 50, include_revoked: bool = False,
) -> tuple[list[dict[str, object]], int]:
    """Admin kliens-lista, lapozva, alapból csak az aktív (nem visszavont) klienseket."""
    with SessionLocal() as db:
        query = db.query(oauthclient_model.OAuthClient)
        if not include_revoked:
            query = query.filter(~oauthclient_model.OAuthClient.revoked)
        total = query.count()
        rows = (
            query.order_by(oauthclient_model.OAuthClient.created_at.desc())
            .offset(offset).limit(limit).all()
        )
        return [_client_summary(c) for c in rows], total


def revoke_client(ip: str, client_id: str) -> bool:
    """Admin: klienst ÉS minden hozzá kiadott élő access/refresh tokent azonnal
    visszavon — a puszta kliens-revoke önmagában csak a jövőbeli token-kiadást
    blokkolná, a már kiadott (ellopott vagy visszaélésre használt) tokenek addig
    élnének, amíg le nem járnak."""
    try:
        cid = UUID(str(client_id))
    except (ValueError, TypeError):
        return False
    with SessionLocal() as db:
        client_row = db.query(oauthclient_model.OAuthClient).filter(
            oauthclient_model.OAuthClient.client_id == cid).first()
        if client_row is None:
            return False
        client_row.revoked = True
        db_id = client_row.id
        db.query(oauth_access_tokens_model.OAuthAccessToken).filter(
            oauth_access_tokens_model.OAuthAccessToken.client_id == db_id,
            ~oauth_access_tokens_model.OAuthAccessToken.revoked,
        ).update({"revoked": True}, synchronize_session=False)
        db.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
            oauth_refresh_tokens_model.OAuthRefreshToken.client_id == db_id,
            ~oauth_refresh_tokens_model.OAuthRefreshToken.revoked,
        ).update({"revoked": True}, synchronize_session=False)
        audit.record_defensive(db, AuditAction.OAUTH_CLIENT_REVOKED, target_type="oauth_client",
                               target_id=db_id, client_id=str(cid))
        db.commit()
    logger.auth(ip, {"event": "OAuthClientRevoked", "client_id": str(client_id)},
                "OAuth kliens admin által visszavonva.")
    return True


def purge_stale_unused_clients(idle_ttl_days: int | None = None) -> int:
    """Visszavonja azokat a DCR-regisztrált klienseket, amelyek `idle_ttl_days` napnál
    régebben lettek regisztrálva, és sosem jutottak el a token kiadásig (soha nem volt
    hozzájuk `OAuthAccessToken`). Kézzel regisztrált (nem-DCR, `client_id_issued_at IS
    NULL`) kliensek sosem érintettek. A CleanupScheduler hívja periodikusan; visszaadja
    a visszavont kliensek számát."""
    ttl_days = idle_ttl_days if idle_ttl_days is not None else config.OAUTH_DCR_CLIENT_IDLE_TTL_DAYS
    cutoff = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=ttl_days)
    revoked = 0
    with SessionLocal() as db:
        candidates = db.query(oauthclient_model.OAuthClient).filter(
            oauthclient_model.OAuthClient.client_id_issued_at.is_not(None),
            oauthclient_model.OAuthClient.client_id_issued_at < cutoff,
            ~oauthclient_model.OAuthClient.revoked,
        ).all()
        for c in candidates:
            has_tokens = db.query(oauth_access_tokens_model.OAuthAccessToken.id).filter(
                oauth_access_tokens_model.OAuthAccessToken.client_id == c.id,
            ).first() is not None
            if not has_tokens:
                c.revoked = True
                revoked += 1
                logger.auth(
                    False, {"event": "OAuthClientAutoRevoked", "client_id": str(c.client_id), "client_id_issued_at": str(c.client_id_issued_at)},
                    "Inaktív DCR kliens automatikusan visszavonva.")
        db.commit()
    return revoked
