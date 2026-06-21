from db.session import SessionLocal
from models import oauth_access_tokens_model, user_model
from core import AuthenticationError, config
from uuid import UUID
import datetime


class GetUserIdFromJti():
    """
    JTI alapján a felhasználó azonosítóját lekéri.
    Paraméterek:
        ip: A kérés IP címe.
        jti: A JTI.
    Visszatérési érték:
        A felhasználó azonosítója.
    Kivételek:
        AuthenticationError: Ha a JTI nem található.
    """

    def __init__(self, ip: str, jti: str):
        self.ip = ip
        self.jti = jti

    def __call__(self):
        return self.__get_user_id()

    def __get_user_id(self) -> UUID | None:
        with SessionLocal() as Session:
            db_access_token = (
                Session.query(oauth_access_tokens_model.OAuthAccessToken)
                .join(user_model.User, user_model.User.id == oauth_access_tokens_model.OAuthAccessToken.user_id)
                .filter(oauth_access_tokens_model.OAuthAccessToken.token == self.jti)
                # SECURITY FIX: VULN-001
                .filter(oauth_access_tokens_model.OAuthAccessToken.revoked is False)
                # SECURITY FIX: VULN-001
                .filter(oauth_access_tokens_model.OAuthAccessToken.expires_at > datetime.datetime.now(config.Timezone_OBJ))
                .filter(user_model.User.is_active is True)  # SECURITY FIX: VULN-002
                .first()
            )
            if db_access_token:
                return db_access_token.user_id
            else:
                raise AuthenticationError(
                    ip=self.ip, message="Érvénytelen munkamenet.")  # SECURITY FIX: VULN-001
