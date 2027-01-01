
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_access_tokens_model
from utils import UsernameGet
from core import config, logger, AppError, AuthenticationError
from services.auth.auth_utils import jticreate, jwttokenencoded
from uuid import UUID


class AccessTokenCreate():
    """
    Access token létrehozására szolgáló helper objektum.

    Példa:
        access_token = AccessTokenCreate(ip="127.0.0.1",user_id="1234567890",db_client_id="1234567890",scopes=["read","write"])

    Paraméterek:
        ip: A kérés IP címe.
        user_id: A felhasználó azonosítója.
        db_client_id: Az adatbázisból a oszlop id azonosítója.

    Visszatérési érték:
        A generált access token.

    Kivételek:
        AuthenticationError: Ha a felhasználó nem található.
        InvalidTokenError: Ha a token érvénytelen.
        InvalidTokenError: Ha a token lejárt.
        InvalidTokenError: Ha a token visszavonásra került.
        InvalidTokenError: Ha a token érvénytelen visszavonási állapot.
        InvalidTokenError: Ha a token érvénytelen lejárati állapot.
        InvalidTokenError: Ha a token érvénytelen visszavonási állapot.
    """
    def __new__(cls, ip: str, user_id: UUID, db_client_id: UUID | None, return_id: bool = False,  # type: ignore[misc]
                scopes: list[str] | None = None, audience: str | None = None,
                client_id: str | None = None, actor: dict | None = None, ttl_minutes: int = 30,
                cimd_client_id: str | None = None, device_id: UUID | None = None):
        # CIMD (docs/oauth_cimd_migration_terv_hu.md) kliensnek nincs oauth_clients sora ->
        # db_client_id helyett cimd_client_id (a client_id URL) tárolódik — PONTOSAN az
        # egyiknek kell kitöltve lennie (ugyanezt a DB CHECK constraint is kikényszeríti).
        if (db_client_id is None) == (cimd_client_id is None):
            raise AppError(
                message="Pontosan az egyiknek kitöltve kell lennie: db_client_id vagy cimd_client_id.",
                extra={}, ip=ip)
        username = UsernameGet(ip=ip, user_id=user_id)
        jti = jticreate.JTICreate()
        aud = audience or config.OAUTH_RESOURCE_URI
        scope_str = " ".join(scopes) if scopes else None
        jwt = jwttokenencoded.JwtTokenEncoded(
            user_id, jti, minutes=ttl_minutes, iss=config.OAUTH_ISSUER, aud=aud,
            scope=scope_str, client_id=client_id, act=actor)
        exp = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=ttl_minutes)
        logger.debug(True, {"exp": str(exp)}, "ACCESS_TOKEN CREATE")
        if username is not None:
            name = cls.__createname(username=username)
        else:
            raise AuthenticationError(message="A felhasználó nem található.", extra={}, ip=ip)
        with SessionLocal() as Session:
            new_token = oauth_access_tokens_model.OAuthAccessToken(
                user_id=user_id,
                client_id=db_client_id,
                cimd_client_id=cimd_client_id,
                name=name,
                device_id=device_id,
                expires_at=exp,
                token=jti,
                scopes=scopes,
                audience=aud,
                act=actor,
            )
            Session.add(new_token)
            Session.commit()
            Session.refresh(new_token)
            token_id = new_token.id
        logger.auth(ip, {"user_id": str(user_id)}, "Access token létrehozva.")
        if return_id:
            return {"id": token_id, "access_token": jwt}
        else:
            return jwt

    @classmethod
    def __createname(cls, username: str | None):
        if username is not None:
            now = datetime.datetime.now(config.Timezone_OBJ)
            plain_text: bytes = str(str(now) + str(username)).encode("utf-8")
            return hashlib.sha256(plain_text).hexdigest()
