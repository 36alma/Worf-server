import datetime
from db.session import SessionLocal
import secrets
import hashlib
from models import oauth_refresh_tokens_model
from sqlalchemy.exc import IntegrityError
from core import logger, config
from uuid import UUID


class RefreshTokenCreate():
    """
    Refresh token létrehozására szolgáló helper objektum.

    Példa:
        refresh_token = RefreshTokenCreate(ip="127.0.0.1",user_id="1234567890",access_token_id="1234567890")
        if refresh_token:
            return refresh_token
        else:
            raise InvalidTokenError(ip=self.ip,message=f"(USER_ID:{user_id}) A refresh token nem létrehozható.")

    Paraméterek:
        ip: A kérés IP címe.
        user_id: A felhasználó azonosítója.
        access_token_id: Az access token azonosítója.
    """
    def __new__(cls, ip: str, user_id: UUID, access_token_id: UUID,  # type: ignore[misc]
                family_id: UUID | None = None, scopes: list[str] | None = None,
                client_id: UUID | None = None) -> str:
        expires_at = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(
            days=config.OAUTH_REFRESH_TOKEN_TTL_DAYS)
        token = cls.__createtoken()
        with SessionLocal() as Session:
            new_refresh = oauth_refresh_tokens_model.OAuthRefreshToken(
                id=hashlib.sha512(
                    token.encode('utf-8')).hexdigest(),
                user_id=user_id,
                access_token_id=access_token_id,
                expires_at=expires_at,
                family_id=family_id,
                scopes=scopes,
                client_id=client_id)
            while True:
                try:
                    Session.add(new_refresh)
                    Session.commit()
                    break
                except IntegrityError:
                    Session.rollback()
                    token = cls.__createtoken()
                    new_refresh.id = hashlib.sha512(token.encode('utf-8')).hexdigest()
            logger.auth(
                ip=ip,
                types="RefreshTokenCreate",
                e=f"(USER_ID:{user_id}) Refresh token létrehozva.")
            return token

    @classmethod
    def __createtoken(cls):
        # SECURITY: kriptográfiailag erős, nagy entrópiájú forrás (uuid7 helyett), majd
        # sha512-vel tárolva. (5. sáv.)
        return hashlib.sha512(secrets.token_urlsafe(32).encode(encoding="utf-8")).hexdigest()
