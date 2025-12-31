from utils import Emailcheck
from models import user_model, forget_password_tokens_model
from core import passwordmanger, UserNotFoundError, AuthenticationError,DataEncryption
from db.session import SessionLocal
from schemas.IN import UserForgetPassword
from core import logger
from conf.notifiers.structures.auth.forget_password import ForgetPasswordNotifier
from services.notifiers.Main.notifiers import Notifiers
import asyncio
class Auth_Forget_Password_Class():
    def __init__(self,ip:str,user:UserForgetPassword):
        self.ip = ip
        self.user = user
    def __call__(self):
        user_email_valid = Emailcheck(self.user.email)
        if user_email_valid:
            with SessionLocal() as session:
                self.db_user_id = session.query(user_model.User.id).filter(user_model.User.email == self.user.email).first()
            if self.db_user_id:
                    self.__record_forget_password_token()
                    self.__send_forget_password_message()
                    logger.auth(ip=self.ip,types="ForgetPassword",e=f"(USER_ID:{self.user_id}) Jelszó visszaállító email küldve.")
                    return {"message": "Jelszó visszaállító email küldve."}
            elif not self.db_user_id:
                raise UserNotFoundError(ip=self.ip,message=f"(USER_MAIL:{self.user.email}) A megadott email címhez nem található felhasználó.")
            else:
                raise AuthenticationError(ip=self.ip,message=f"(USER_MAIL:{self.user.email}) Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not user_email_valid:
            raise AuthenticationError(ip=self.ip,message=f"(USER_MAIL:{self.user.email}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(ip=self.ip,message=f"(USER_MAIL:{self.user.email}) Ismeretlen hiba történt az email ellenőrzése során.")
        
    def __record_forget_password_token(self):
        with SessionLocal() as session:
            token = passwordmanger.GenerateToken()
            new_token = forget_password_tokens_model.ForgetPasswordToken(user_id=self.db_user_id,token=self.__token_encryption(token),expires_at=passwordmanger.TokenExpireTime(minutes=30),used=False)
            session.add(new_token)
            session.commit()
            self.token = token
            self.user_id = new_token.user_id
            logger.auth(ip=self.ip,types="ForgetPassword",e=f"(USER_ID:{self.db_user_id}) Jelszó visszaállító token létrehozva.")
    
    def __send_forget_password_message(self):
        forget_password = ForgetPasswordNotifier(receiver_user_id=self.user_id,token=self.token)
        notifiers = Notifiers(ip=self.ip,types=["mail"],message_obj=forget_password)
        asyncio.run(notifiers())
    
    def __token_encryption(self,token:str):
        dataencryption = DataEncryption()
        return dataencryption.encrypt(data=token)