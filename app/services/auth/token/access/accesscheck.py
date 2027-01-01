from services.auth.auth_utils import jwttokendecoded
from db.session import SessionLocal
from models import oauth_access_tokens_model, user_model
import datetime
from core import config, AuthenticationError, InvalidTokenError, logger


class AccessTokenCheck():
    """
    Access token ellenőrzése
    Paraméterek:
        ip: IP cím
        access_token: Access token
    Visszatérési érték:
        bool: True ha a access token érvényes, False ha a access token érvénytelen
    Kivételek:
        AuthenticationError: Ha a access token érvénytelen
        InvalidTokenError: Ha a access token lejárt
        InvalidTokenError: Ha a access token visszavont
        InvalidTokenError: Ha a access token nem található
    Példa:
        access_token_check = AccessTokenCheck(ip="127.0.0.1",access_token="1234567890")
        if access_token_check:
            print("A access token érvényes.")
        else:
            print("A access token érvénytelen.")
    """

    def __init__(self, ip: str, access_token: str) -> None:
        self.ip = ip
        self.access_token = access_token

    def __call__(self) -> bool | None:
        payload = jwttokendecoded.JWTTokenDecoded(ip=self.ip, token=self.access_token)
        if payload:
            token = payload["jti"]
            with SessionLocal() as Session:
                db = (
                    Session.query(oauth_access_tokens_model.OAuthAccessToken)
                    .join(user_model.User, user_model.User.id == oauth_access_tokens_model.OAuthAccessToken.user_id)
                    .filter(oauth_access_tokens_model.OAuthAccessToken.token == token)
                    .filter(user_model.User.is_active == True)  # SECURITY FIX: VULN-002
                    .filter(user_model.User.owner_confirmation_required_at.is_(None))
                    .first()
                )
                if db:
                    if not db.revoked:
                        logger.debug(self.ip, {"record_id": str(db.id), "db_expires_at": str(db.expires_at)}, "Access token ellenőrzés.")
                        if db.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                            return True
                        elif db.expires_at < datetime.datetime.now(config.Timezone_OBJ):
                            raise InvalidTokenError(
                                ip=self.ip, message="A hozzáférési token lejárt.", extra={})
                        else:
                            raise InvalidTokenError(
                                ip=self.ip, message="Érvénytelen token lejárati állapot.", extra={})
                    elif db.revoked:
                        raise InvalidTokenError(
                            ip=self.ip, message="A hozzáférési token vissza lett vonva.", extra={})
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message="Érvénytelen visszavonási állapot.", extra={})
                else:
                    raise AuthenticationError(
                        ip=self.ip, message="Érvénytelen munkamenet.", extra={})  # SECURITY FIX: VULN-001
        else:
            raise AuthenticationError(
                ip=self.ip, message="A payload hiányzik vagy érvénytelen.", extra={})
