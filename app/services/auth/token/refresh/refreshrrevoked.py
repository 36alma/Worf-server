import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config, InvalidTokenError, logger
from core.logger import redact
import hashlib


class RefreshTokenRevoked():
    """
    Refresh token visszavonására szolgáló helper objektum.
    Paraméterek:
        ip: A kérés IP címe.
        refresh_token: A refresh token.

    Visszatérési érték:
        A refresh token visszavonásának eredménye.

    Kivételek:
        InvalidTokenError: Ha a refresh token érvénytelen.
        InvalidTokenError: Ha a refresh token lejárt.
        InvalidTokenError: Ha a refresh token visszavonásra került.

    Példa:
        refresh_token_revoked = RefreshTokenRevoked(ip="127.0.0.1",refresh_token="1234567890")()
        if refresh_token_revoked == True:
            return {"message": "A refresh token visszavonva."}
    """

    def __init__(self, ip: str, refresh_token: str) -> None:
        self.ip = ip
        self.refresh_token = refresh_token

    def __call__(self) -> bool | None:
        with SessionLocal() as Session:
            rft = Session.query(
                oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == hashlib.sha512(
                    self.refresh_token.encode()).hexdigest()).first()
            now = datetime.datetime.now(config.Timezone_OBJ)
            if rft:
                if rft.expires_at > now:
                    rft.revoked = True
                    Session.commit()
                    logger.auth(ip=self.ip, types="RefreshTokenRevoked",
                                e=f"(USER_ID:{rft.user_id}) Refresh token visszavonva.")
                    return True
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(USER_ID:{
                            rft.user_id}) A refresh token lejárt.")
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOKEN:{
                        redact(
                            self.refresh_token)}) A refresh token nem található.")  # SECURITY FIX: VULN-005
