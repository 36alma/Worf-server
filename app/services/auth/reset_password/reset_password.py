from db.session import SessionLocal
from core import passwordmanger, AuthenticationError, UserNotFoundError, InvalidTokenError
from models import forget_password_tokens_model,user_model
from schemas import UserResetPassword
import datetime
from core import config
class Auth_Reset_Password_Class():
    def __new__(cls,user:UserResetPassword):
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
                                    # TODO BEFEJEZNI
                                else:
                                    raise AuthenticationError("Hiba történt a jelszó visszaállító token frissítése során.")
                        else:
                            raise UserNotFoundError("A felhasználó nem található a jelszó visszaállítása során.")
                elif user.newpassword != user.newpassword_rep:
                    raise AuthenticationError("Az új jelszavak nem egyeznek.")
                else:
                    raise AuthenticationError("Ismeretlen hiba történt az új jelszavak ellenőrzése során.")
            else:
                raise AuthenticationError("A jelszó visszaállító token lejárt.")
        else:
            raise InvalidTokenError("Érvénytelen jelszó visszaállító token.")