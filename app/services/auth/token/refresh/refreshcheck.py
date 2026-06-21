import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config, InvalidTokenError, logger
from core.logger import redact
import hashlib


class RefreshTokenCheck():
    def __init__(self, ip: str, refresh_token: str) -> None:
        self.ip = ip
        self.refresh_token = refresh_token

    def __call__(self) -> bool | None:
        with SessionLocal() as Session:
            now = datetime.datetime.now(config.Timezone_OBJ)
            db_rft = Session.query(
                oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == hashlib.sha512(
                    self.refresh_token.encode()).hexdigest()).first()
            if db_rft:
                if db_rft.revoked == False:
                    if db_rft.expires_at > now:
                        logger.auth(ip=self.ip, types="RefreshTokenCheck",
                                    e=f"(USER_ID:{db_rft.user_id}) A token létrehozva.")
                        return True
                    elif db_rft.expires_at < now:
                        logger.auth(ip=self.ip, types="RefreshTokenCheck",
                                    e=f"(USER_ID:{db_rft.user_id}) A token lejárt.")
                        return True
                elif db_rft.revoked == True:
                    logger.auth(ip=self.ip, types="RefreshTokenCheck",
                                e=f"(USER_ID:{db_rft.user_id}) A token visszavont.")
                    return True
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(USER_ID:{
                            db_rft.user_id}) A token érvénytelen.")
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOKEN:{
                        redact(
                            self.refresh_token)}) token nem található vagy érvénytelen.")  # SECURITY FIX: VULN-005
        return None
