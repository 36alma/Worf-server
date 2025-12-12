from db.session import SessionLocal
from core import logger, InvalidTokenError,config
from models import push_tokens_model
import re
import datetime
class PushDeactive():
    def __init__(self) -> None:
        self.vaild = self.__pushtokenvalidator__

    @property
    def push_token(self) -> str:
        return self.push_token
    
    @property
    def ip(self) -> str:
        return self.ip

    @property
    def user_id(self) -> str:
        return self.user_id

    def __call__(self) -> Any:
        if self.vaild == True:
            self.__removedb__
        else:


    def __removedb__(self):
        with SessionLocal() as Session:
            db_token = Session.query(push_tokens_model.PushTokens).filter(push_tokens_model.PushTokens.token == self.push_token).first()
            if db_token:
                if db_token.is_active == True:
                    db_token.is_active = False
                    db_token.update_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                    logger.Log(ip=self.ip,e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token deaktiválva.")
                else:
                    logger.debug(ip=self.ip,e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token már inaktív.")
            else:
                raise InvalidTokenError(ip=self.ip,message=f"(PUSH_TOKEN:{self.push_token}) Push token nem található.")



    def __pushtokenvalidator__(self):
        if type(self.push_token) is str:
            if re.fullmatch(r".+",self.push_token):
                if re.match(rf"^{re.escape("ExpoPushToken[")}",self.push_token) or re.match(rf"^{re.escape("ExponentPushToken[")}",self.push_token) and re.search(r"]$", self.push_token):
                    return True
                else:
                    raise InvalidTokenError(f"(USER_ID:{self.user_id}) (PUSH_TOKEN:{self.push_token}) Érvénytelen push token formátum.")

            else:
                raise InvalidTokenError(f"(USER_ID:{self.user_id}) (PUSH_TOKEN:{self.push_token}) A push token nem lehet üres.")
    
