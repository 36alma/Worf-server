"""Egy felhasználó összes munkamenetének (access + refresh token) visszavonása.

Jelszócsere / jelszó-visszaállítás után a korábban kiadott tokenek nem maradhatnak érvényesek.
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from uuid import UUID

from core import config, logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model


def revoke_user_sessions(ip: str, user_id: UUID, keep_jti: str | None = None) -> int:
    """A felhasználó összes még érvényes tokenjének visszavonása.

    `keep_jti`: az itt megadott access token (és a hozzá tartozó refresh token) megmarad,
    így a jelszót cserélő saját munkamenet nem szakad meg. Visszatérés: a visszavont
    access tokenek száma.
    """
    access = oauth_access_tokens_model.OAuthAccessToken
    refresh = oauth_refresh_tokens_model.OAuthRefreshToken
    with SessionLocal() as Session:
        access_filters = [access.user_id == user_id, ~access.revoked]
        refresh_filters = [refresh.user_id == user_id, ~refresh.revoked]
        if keep_jti:
            kept = Session.query(access).filter(access.token == keep_jti, access.user_id == user_id).first()
            if kept is not None:
                access_filters.append(access.id != kept.id)
                refresh_filters.append(refresh.access_token_id != kept.id)
        revoked_access = Session.query(access).filter(*access_filters).update(
            {access.revoked: True}, synchronize_session=False)
        Session.query(refresh).filter(*refresh_filters).update(
            {refresh.revoked: True, refresh.session_ended_at: datetime.datetime.now(config.Timezone_OBJ)},
            synchronize_session=False)
        audit.record_defensive(Session, AuditAction.AUTH_SESSION_REVOKED, target=user_id,
                               details={"count": revoked_access})
        Session.commit()
    logger.auth(ip, {"revoked_access": revoked_access, "user_id": str(user_id)}, "Az összes munkamenet visszavonva.")
    _security_log(ip, user_id)
    return revoked_access


def _security_log(ip: str, user_id: UUID) -> None:
    from core.security.account_protection.log.accountsecuritylogs import (
        AccountSecurityLogsService)
    try:
        AccountSecurityLogsService(
            ip=ip, user_id=str(user_id),
            action="SESSION_REVOKED", reason="SESSION_REVOKED", type="NOTICE")()
    except Exception as exc:  # noqa: BLE001 - a security-log hibája ne dobja el a fő flow-t
        logger.error(ip, {"error_type": type(exc).__name__, "error_message": str(exc)}, "Session-revocation security-log hiba.")
