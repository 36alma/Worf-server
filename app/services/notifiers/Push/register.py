from models import user_model, push_tokens_model,oauth_access_tokens_model
from schemas.IN import push
from services.auth.token.access import accesscheck
from db.session import SessionLocal
from services.auth.token.access import accessjti
import datetime
from core import config, InvalidTokenError,UserNotFoundError,UserIsInactive,logger
import re
class PushRegister():
    """
    TODO LE KELL DOKUMETÁLNI
    """
    def __init__(self,ip:str,push:push.RegisterTokenRequest):
        self.push = push
        self.Bearer = self.push.Bearer
        self.ip = ip
        if self.Bearer:
            if self.__checktoken__(self.Bearer):
                self.user_access: bool = True
                self.jti = accessjti.AccessTokenJTI(self.ip,self.Bearer)
                self.user_id = self.__user_id__()
                if self.__pushtokenvalidator__ == True:
                    self.token = self.push.token
                    self.device_type = self.push.device_type
                    self.device_name = self.push.device_name
                
    def add_db(self):
        with SessionLocal() as Session:
            new_data = push_tokens_model.PushTokens(user_id=self.user_id,token=self.token,device_type=self.device_type,device_name=self.device_name)
            db_user = Session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active == True:
                    Session.add(new_data)
                    Session.commit()
                    logger.info(self.ip,f"(USER_ID:{db_user.id}) Új push token regisztrálva.")
                    return {"message": "Sikeres push token regisztráció.", "status_code": 200}
                elif db_user.is_active == False:
                    raise UserIsInactive(f"(USER_ID:{db_user.id})")
            else:
                raise UserNotFoundError(f"(ACCESS_TOKEN:{self.Bearer})")

    def __user_id__(self):
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == self.jti).first()
            if db_access_token:
                if db_access_token.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                    return db_access_token.user_id
                else:
                    raise InvalidTokenError(f"(ACCESS_TOKEN:{self.Bearer}) A hozzáférési token lejárt.")
            else:
                raise InvalidTokenError(f"(ACCESS_TOKEN:{self.Bearer}) A hozzáférési token nem található.")
    
    def __pushtokenvalidator__(self):
        if type(self.push.token) is str:
            if re.fullmatch(r".+",self.push.token):
                if re.match(rf"^{re.escape("ExpoPushToken[")}",self.push.token) or re.match(rf"^{re.escape("ExponentPushToken[")}",self.push.token) and re.search(r"]$", self.push.token):
                    return True
                else:
                    raise InvalidTokenError(f"(ACCESS_TOKEN:{self.Bearer}) Érvénytelen push token formátum.")

            else:
                raise InvalidTokenError(f"(ACCESS_TOKEN:{self.Bearer}) A push token nem lehet üres.")
    
    def __checktoken__(self,token:str):
        return accesscheck.AccessTokenCheck(self.ip,token)

