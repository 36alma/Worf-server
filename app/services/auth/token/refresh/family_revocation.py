"""Refresh-token rotation family visszavonása (reuse-detection közös logikája).

Egy már rotált (revoked) refresh token újbóli bemutatása token-lopásra utal (RFC 6819
§5.2.2.3). Ilyenkor a teljes rotációs family-t (minden refresh + a hozzájuk tartozó access
token) visszavonjuk, és security-audit bejegyzést írunk. A natív (`token.py`) és az OAuth
(`token_grant.py`) refresh-út is ezt használja.
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from uuid import UUID

from core import config, logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model


def log_reuse_security_event(ip: str, user_id: UUID) -> None:
    """Security-audit bejegyzés refresh-reuse (token-lopás gyanú) esetén; sosem buktatja
    a hívó fő flow-ját."""
    from core.security.account_protection.log.accountsecuritylogs import (
        AccountSecurityLogsService)
    try:
        AccountSecurityLogsService(
            ip=ip, user_id=str(user_id),
            action="SESSION_REVOKED", reason="TOKEN_REPLAY_DETECTED", type="ALERT")()
    except Exception as exc:  # noqa: BLE001 - a security-log hibája ne dobja el a választ
        logger.error(ip, {"error_type": type(exc).__name__, "error_message": str(exc)}, "Refresh-reuse security-log hiba.")


def revoke_family_tokens(family_id: UUID | None, trigger_token_id: str) -> int:
    """A rotációs family minden refresh tokenjének és a hozzájuk tartozó access tokeneknek
    a visszavonása, naplózás nélkül. `family_id=None` (legacy sor) esetén csak a kiváltó
    sort vonjuk vissza. Visszatérés: az érintett access tokenek száma."""
    now = datetime.datetime.now(config.Timezone_OBJ)
    access_ids: list[UUID] = []
    with SessionLocal() as Session:
        query = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken)
        if family_id is not None:
            rows = query.filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.family_id == family_id
            ).with_for_update().all()
        else:
            rows = query.filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == trigger_token_id
            ).with_for_update().all()
        for r in rows:
            access_ids.append(r.access_token_id)
            if not r.revoked:
                r.revoked = True
                r.rotated_at = r.rotated_at or now
        Session.commit()

    if access_ids:
        with SessionLocal() as Session:
            Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.id.in_(access_ids),
                ~oauth_access_tokens_model.OAuthAccessToken.revoked,
            ).update(
                {oauth_access_tokens_model.OAuthAccessToken.revoked: True},
                synchronize_session=False)
            Session.commit()

    return len(access_ids)


def revoke_family(ip: str, family_id: UUID | None, user_id: UUID,
                  trigger_token_id: str) -> None:
    """A teljes rotációs family (minden refresh + a hozzájuk tartozó access token)
    visszavonása reuse-detection esetén, majd security-log."""
    revoked_access = revoke_family_tokens(family_id, trigger_token_id)
    logger.auth(ip, {"revoked_access": revoked_access, "user_id": str(user_id)},
                "refresh-reuse -> family visszavonva.")
    log_reuse_security_event(ip, user_id)
    audit.record_done(AuditAction.AUTH_REFRESH_REUSED, target=user_id, outcome="denied")
