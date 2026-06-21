from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import logger


class OldRefreshTokenRevoked():
    """
    Old refresh token visszavonására szolgáló helper objektum.
    Paraméterek:
        oauth_refresh: A refresh token.

    Visszatérési érték:
        A refresh token visszavonásának eredménye.

    Kivételek:
        InvalidTokenError: Ha a refresh token érvénytelen.
        InvalidTokenError: Ha a refresh token lejárt.
        InvalidTokenError: Ha a refresh token visszavonásra került.

    Példa:
        old_refresh_token_revoked = OldRefreshTokenRevoked(oauth_refresh="1234567890")
        if old_refresh_token_revoked == True:
            return {"message": "A refresh token visszavonva."}
    """
    def __new__(cls, oauth_refresh: type[oauth_refresh_tokens_model.OAuthRefreshToken]):  # type: ignore[misc]
        with SessionLocal() as session:
            old_refresh_token = session.query(oauth_refresh).filter(
                oauth_refresh.id == hash, oauth_refresh.revoked == False).first()
            if old_refresh_token:
                old_refresh_token.revoked = True
                session.commit()
                logger.auth(
                    ip=False,
                    types="OldRefreshTokenRevoked",
                    e=f"Old refresh token {
                        oauth_refresh.id} visszavonva.")
            else:
                logger.auth(ip=False, types="OldRefreshTokenRevoked",
                            e="Old refresh token not found or already revoked.")
