"""OAuth token visszavonás (RFC 7009): az OAuth kliensek kijelentkezése.

Akár a refresh, akár az access tokent küldi a kliens, a teljes munkamenet lezárul. Egy kliens csak a
saját tokenjét vonhatja vissza; ismeretlen, idegen vagy már visszavont tokenre a válasz ugyanaz (200).
"""
import hashlib
from uuid import UUID

from core import logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.auth.auth_utils import jwttokendecoded
from services.oauth import oauth_errors
from services.oauth.client_validation import LoadedClient
from services.oauth.token_grant import load_and_auth_client
from services.security.sessions import end_refresh_family

Access = oauth_access_tokens_model.OAuthAccessToken
Refresh = oauth_refresh_tokens_model.OAuthRefreshToken


def _revoke_refresh(token: str, client: LoadedClient) -> UUID | None:
    token_id = hashlib.sha512(token.encode()).hexdigest()
    with SessionLocal() as db:
        row = db.query(Refresh).filter(Refresh.id == token_id).first()
        if row is None or row.client_id != client.db_id or row.session_ended_at is not None:
            return None
        user_id, family_id = row.user_id, row.family_id
    end_refresh_family(family_id, token_id)
    return user_id


def _revoke_access(ip: str, token: str, client: LoadedClient) -> UUID | None:
    payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=token, verify_exp=False)
    if not payload:
        return None
    with SessionLocal() as db:
        access = db.query(Access).filter(Access.token == str(payload["jti"])).first()
        if access is None or access.revoked:
            return None
        if access.cimd_client_id is not None:
            owned = access.cimd_client_id == client.client_id
        else:
            owned = access.client_id == client.db_id
        if not owned:
            return None
        user_id, access_id = access.user_id, access.id
        refresh = db.query(Refresh.id, Refresh.family_id).filter(Refresh.access_token_id == access_id).first()
    if refresh is not None:
        end_refresh_family(refresh[1], refresh[0])
    with SessionLocal() as db:
        db.query(Access).filter(Access.id == access_id).update({Access.revoked: True}, synchronize_session=False)
        db.commit()
    return user_id


def revoke_token(ip: str, params: dict[str, str | None]) -> None:
    token = params.get("token")
    if not token:
        raise oauth_errors.OAuthError(oauth_errors.INVALID_REQUEST, "Hiányzó token.")
    client = load_and_auth_client(params)
    user_id = _revoke_refresh(token, client) or _revoke_access(ip, token, client)
    if user_id is None:
        return
    logger.auth(ip, {"event": "OAuthTokenRevoked", "user_id": str(user_id), "client_id": str(client.client_id)},
                "OAuth token visszavonva.")
    audit.record_done(AuditAction.AUTH_LOGOUT, actor=user_id, target=user_id)
