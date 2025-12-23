from db.session import SessionLocal
from core import passwordmanger, AuthenticationError, UserNotFoundError, InvalidTokenError, logger
from models import forget_password_tokens_model,user_model
from schemas.IN import UserResetPassword
import datetime
from core import config
class Auth_Reset_Password_Class():
    def __new__(cls,ip:str,user:UserResetPassword):
        with SessionLocal() as session:
                db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == user.token,
                forget_password_tokens_model.ForgetPasswordToken.used == False
                ).first()
        if db_user_token:
            if datetime.datetime.now(config.Timezone_OBJ).timestamp() < db_user_token.expires_at:
                if user.newpassword == user.newpassword_rep:
                    hashed_new_password:str = str(passwordmanger.Hasher(user.newpassword))
                    print(hashed_new_password)
                    with SessionLocal() as session:
                        db_user_password = session.query(user_model.User).filter(user_model.User.id == db_user_token.user_id).first()
                        if db_user_password: 
                            db_user_password.password = hashed_new_password
                            session.commit()
                            with SessionLocal() as session:
                                db_password_reset_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                                    forget_password_tokens_model.ForgetPasswordToken.token == user.token).first()
                                if db_password_reset_token:
                                    db_password_reset_token.used = True
                                    session.commit()
                                    logger.auth(ip=ip,types="ResetPassword",e=f"(USER_ID:{db_user_password.id}) Jelszó visszaállítva.")
                                else:
                                    raise AuthenticationError(ip=ip,message="Hiba történt a jelszó visszaállító token frissítése során.")
                        else:
                            raise UserNotFoundError(ip=ip,message="A felhasználó nem található a jelszó visszaállítása során.")
                elif user.newpassword != user.newpassword_rep:
                    raise AuthenticationError(ip=ip,message="Az új jelszavak nem egyeznek.")
                else:
                    raise AuthenticationError(ip=ip,message="Ismeretlen hiba történt az új jelszavak ellenőrzése során.")
            else:
                raise AuthenticationError(ip=ip,message="A jelszó visszaállító token lejárt.")
        else:
            raise InvalidTokenError(ip=ip,message="Érvénytelen jelszó visszaállító token.")


    def __check_token(self):
        with SessionLocal() as session:
            db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == self.user.token,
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
                forget_password_tokens_model.ForgetPasswordToken.token == self.user.token).first()
            if db_password_reset_token:
                db_password_reset_token.used = True
                session.commit()
                logger.auth(ip=self.ip,types="ResetPassword",e=f"(USER_ID:{self.user_id}) Jelszó visszaállítva.")
                return True
            else:
                raise AuthenticationError(ip=self.ip,message=f"(FORGET_TOKEN:{self.user.token}) Hiba történt a jelszó visszaállító token frissítése során.")