from schemas.IN import UserTotpAuthentication
from db.session import SessionLocal
from models import twofa_model
from core import logger, InvalidTokenError,config
import datetime
class Totp_2FA():
    def __init__(self,ip:str,user:UserTotpAuthentication):
        self.ip = ip
        self.user = user
    
    def __call__(self):
        self.__check_token()

    def __check_token(self):
        with SessionLocal() as Session:
            db_token = Session.query(twofa_model.TwoFA).filter(twofa_model.TwoFA.token == self.user.multi_factor_token).first()
            if db_token:
                if self.__check_token_expiry(db_token.expires_at):
                    logger.debug(True,f"A megadott token érvényes: {db_token.token}")
                    return True
                else:
                    raise InvalidTokenError(ip=self.ip,message=f"(TOKEN:{self.user.multi_factor_token}) A token lejárt.")
            else:
                raise InvalidTokenError(ip=self.ip,message=f"(TOKEN:{self.user.multi_factor_token}) A megadott token nem érvényes.")

    def __check_token_expiry(self,token_expires_at:float):
        if datetime.datetime.now(config.Timezone_OBJ).timestamp() < token_expires_at:
            return True
        else:
            raise InvalidTokenError(ip=self.ip,message=f"(TOKEN:{self.user.multi_factor_token}) A token lejárt.")

    def __check_totp_number_length(self,totp_number:str):
        if len(totp_number) == 6:
            try:
                int(totp_number)
                logger.debug(True,f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvényes.")
                return True
            except ValueError:
                raise InvalidTokenError(ip=self.ip,message=f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvénytelen, nem szám.")
        else:
            raise InvalidTokenError(ip=self.ip,message=f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvénytelen.")

    def __totp_number_strip(self,totp_number:str):
        return totp_number.lower().strip().replace(" ", "")