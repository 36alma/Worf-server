from pydantic_core.core_schema import SerializerFunction
from core import logger, AuthenticationError,UserNotFoundError,InvalidTokenError,InvalidCredentialsError,passwordmanger
from schemas.IN import UserLogin
from models import user_model
from db.session import SessionLocal 
from untils import emailcheck,passwordcheck
from models.user_model import Totp_Type
from services.auth.totp import totpcheck
import secrets
from services.auth.login.login_handel import LoginHandel
class Auth_Login_Class():
    def __init__(self,ip:str,user:UserLogin) -> None:
        self.ip = ip
        self.user = user
    def __call__(self):    
        if self.__email_valid():
            if self.__user_valid():
                if self.__password_valid():
                    if self.__multimulti_factor_check():
                        if self.__totp_is_enabled():
                            pass
                        else:
                            login_handel = LoginHandel(ip=self.ip,device_type=self.user.device_type,safe_device=self.user.safe_device,user_id=self.db_user.id,device_token=self.user.device_token)
                            return login_handel(ip=self.ip,user=self.user)
    
    def __email_valid(self):
        email_check = emailcheck.Emailcheck(self.user.email)
        if email_check == True:
            return True
        else:
            raise AuthenticationError(ip=self.ip,message=f"(CLIENT_ID:{self.user.client_id}) A megadott email cím nem érvényes.")
   
    def __user_valid(self):
            with SessionLocal() as Session:
                db_user = Session.query(user_model.User).filter(user_model.User.email == self.user.email).first()
                if db_user:
                    self.db_user = db_user
                    return True
                else:
                    raise UserNotFoundError(ip=self.ip,message=f"(USER_EMAIL:{self.user.email}) A megadott email címhez nem található felhasználó.")

    def __password_valid(self):
        password = passwordcheck.PasswordCheck(ip=self.ip,id=self.db_user.id,passwordhash=passwordmanger.Hasher(self.user.password))
        if password == True:
            return True
        else:
            raise InvalidCredentialsError(ip=self.ip,message=f"(USER_ID:{self.db_user.id}) Érvénytelen jelszó.")

    def __multimulti_factor_check(self):
        if self.db_user.is_2fa_enable == True:
            return True
        else:
            return False
        
    def __totp_is_enabled(self):
        if self.db_user.totp_type == Totp_Type.TOTP:
            return True
        else:
            return False