from db.session import SessionLocal
from models import oauth_access_tokens_model
import datetime
from core import config, logger, InvalidTokenError, UserNotFoundError


class AccessTokenRevoked():
    """
    Access token visszavonására szolgáló helper objektum.
    Paraméterek:
        ip: A kérés IP címe.
        access_token_jti: A access token JTI.

    Visszatérési érték:
        A access token visszavonásának eredménye.

    Kivételek:
        InvalidTokenError: Ha a access token érvénytelen.
        InvalidTokenError: Ha a access token lejárt.
        InvalidTokenError: Ha a access token visszavonásra került.

    Példa:
        access_token_revoked = AccessTokenRevoked(ip="127.0.0.1",access_token_jti="1234567890")()
        if access_token_revoked:
            return {"message": "A access token visszavonva."}
    """

    def __init__(self, ip: str, access_token_jti: str) -> None:
        self.ip = ip
        self.access_token_jti = access_token_jti

    def __call__(self) -> bool | None:
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.token == self.access_token_jti).first()
            now = datetime.datetime.now(config.Timezone_OBJ)
            if db_access_token:
                if not db_access_token.revoked:
                    if db_access_token.expires_at > now:
                        db_access_token.revoked = True
                        Session.commit()
                        logger.auth(self.ip, {"event": "AccessTokenRevoked", "user_id": str(db_access_token.user_id)}, "Access token visszavonva.")
                        return True
                    elif db_access_token.expires_at < now:
                        raise InvalidTokenError(
                            ip=self.ip, message="A access token lejárt.", extra={})
                elif db_access_token.revoked:
                    raise InvalidTokenError(
                        ip=self.ip, message="A access token visszavonásra került.", extra={})
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message="A access token érvénytelen.", extra={})
            else:
                raise UserNotFoundError(
                    ip=self.ip, message="A megadott access token nem található.", extra={})
        return None
