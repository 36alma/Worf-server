import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config, InvalidTokenError, logger
from core.logger import redact
import hashlib


class RefreshTokenCheck():
    """
    Refresh token ellenőrzése.
    Paraméterek:
        ip: A kérés IP címe.
        refresh_token: A refresh token.
        strict: True (alapértelmezett) esetén lejárt vagy visszavont tokenre is hibát dob.
            False esetén csak a nem létező token hiba; a rotáció (`token.py`) ezt használja,
            mert ott a visszavont token újbóli bemutatása reuse-detectiont indít.
    Kivételek:
        InvalidTokenError: Ha a token nem található, (strict módban) lejárt vagy visszavont.
    """

    def __init__(self, ip: str, refresh_token: str, strict: bool = True) -> None:
        self.ip = ip
        self.refresh_token = refresh_token
        self.strict = strict

    def __call__(self) -> bool:
        with SessionLocal() as Session:
            now = datetime.datetime.now(config.Timezone_OBJ)
            db_rft = Session.query(
                oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == hashlib.sha512(
                    self.refresh_token.encode()).hexdigest()).first()
            if not db_rft:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOKEN:{
                        redact(
                            self.refresh_token)}) token nem található vagy érvénytelen.")  # SECURITY FIX: VULN-005
            if db_rft.revoked:
                logger.auth(ip=self.ip, types="RefreshTokenCheck",
                            e=f"(USER_ID:{db_rft.user_id}) A token visszavont.")
                if self.strict:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(USER_ID:{db_rft.user_id}) A refresh token visszavont.")
                return True
            if db_rft.expires_at <= now:
                logger.auth(ip=self.ip, types="RefreshTokenCheck",
                            e=f"(USER_ID:{db_rft.user_id}) A token lejárt.")
                if self.strict:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(USER_ID:{db_rft.user_id}) A refresh token lejárt.")
                return True
            logger.auth(ip=self.ip, types="RefreshTokenCheck",
                        e=f"(USER_ID:{db_rft.user_id}) A token érvényes.")
            return True
