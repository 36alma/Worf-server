from db.session import SessionLocal
from core import passwordmanger, AuthenticationError, UserNotFoundError, InvalidTokenError, logger
from models import forget_password_tokens_model,user_model
from schemas.IN import UserResetPassword
import datetime
from core import config
from services.auth.auth_utils import SHACreate
from services.auth.auth_utils import PasswordPolicy
class Auth_Reset_Password_Class():
    """
    Jelszó visszaállítás osztály.
    Paraméterek:
        ip: A kérés IP címe.
        user: A felhasználó adatai.
        reset_token: A jelszó visszaállító token.
    Visszatérési érték:
        A jelszó visszaállítás eredménye.
    
    Kivételek:
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen.
        AuthenticationError: Ha a jelszó visszaállító token lejárt.
        AuthenticationError: Ha a jelszó visszaállító token visszavonásra került.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen visszavonási állapot.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen lejárati állapot.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen visszavonási állapot.
    Példa:
        reset_password = Auth_Reset_Password_Class(ip="127.0.0.1",user=UserResetPassword,reset_token="1234567890")()
        if reset_password:
            return {"message": "Jelszó visszaállítva."}
    """
    def __init__(self,ip:str,user:UserResetPassword,reset_token:str):
        self.ip = ip
        self.user = user
        self.reset_token = SHACreate(reset_token)

    def __call__(self):
        if self.__check_token():
            if self.__check_token_expiry():
                if self.__get_user_id():
                    if self.__check_new_password():
                        password_policy = self.__password_policy()
                        if password_policy == True:
                            self.__generate_new_password()
                            if self.__update_user_password():
                                if self.__update_forget_password_token():
                                    return {"message": "Jelszó visszaállítva."}
                        else:
                            return {"message": "A megadott jelszó nem felel meg a jelszópolitikának.", "errors": password_policy, "status_code": 400}

        
    def __check_token(self):
        with SessionLocal() as session:
            db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == self.reset_token,
                forget_password_tokens_model.ForgetPasswordToken.used == False
            ).first()
        if db_user_token:
            self.db_user_token = db_user_token
            return True
        else:
            raise InvalidTokenError(ip=self.ip,message="Érvénytelen jelszó visszaállító token.")

    def __check_token_expiry(self):
        if datetime.datetime.now(config.Timezone_OBJ).timestamp() < self.db_user_token.expires_at:
            return True
        else:
            raise AuthenticationError(ip=self.ip,message="A jelszó visszaállító token lejárt.")

    def __check_new_password(self):
        if self.user.newpassword == self.user.newpassword_rep:
            return True
        else:
            raise AuthenticationError(ip=self.ip,message="Az új jelszavak nem egyeznek.")

    def __generate_new_password(self):
        try:
            self.hashed_new_password = str(passwordmanger.Hasher(self.user.newpassword))
        except Exception as e:
            raise AuthenticationError(ip=self.ip,message=f"(USER_ID:{self.user_id}) Ismeretlen hiba történt az új jelszó generálása során: {e}")

    def __get_user_id(self):
        with SessionLocal() as session:
            self.user_id = session.query(user_model.User.id).filter(user_model.User.id == self.db_user_token.user_id).first()
        if self.user_id:
            return True
        else:
            raise UserNotFoundError(ip=self.ip,message=f"(USER_ID:{self.user_id}) A felhasználó nem található a jelszó visszaállítása során.")

    def __update_user_password(self):
        with SessionLocal() as session:
            db_user = session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if db_user:
                db_user.password = self.hashed_new_password
                session.commit()
                return True
            else:
                raise UserNotFoundError(ip=self.ip,message=f"(USER_ID:{self.user_id}) A felhasználó nem található a jelszó visszaállítása során.")

    def __update_forget_password_token(self):
        with SessionLocal() as session:
            db_password_reset_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == self.reset_token).first()
            if db_password_reset_token:
                db_password_reset_token.used = True
                session.commit()
                logger.auth(ip=self.ip,types="ResetPassword",e=f"(USER_ID:{self.user_id}) Jelszó visszaállítva.")
                return True
            else:
                raise AuthenticationError(ip=self.ip,message=f"(FORGET_TOKEN:{self.reset_token}) Hiba történt a jelszó visszaállító token frissítése során.")

    def __password_policy(self) -> bool|list[str]:
        if PasswordPolicy(self.user.newpassword) == []:
            return True
        else:
            return PasswordPolicy(self.user.newpassword)