from db.session import SessionLocal
from models import oauth_access_tokens_model
from core import RecordNotFoundError
from uuid import UUID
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
    def __init__(self,ip:str,jti:str):
        self.ip = ip
        self.jti = jti
    def __call__(self):
        return self.__get_user_id()
    def __get_user_id(self) -> UUID|None:
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == self.jti).first()
            if db_access_token:
                return db_access_token.user_id
            else:
                raise RecordNotFoundError(ip=self.ip,message=f"(JTI:{self.jti}) A megadott jti nem található.")