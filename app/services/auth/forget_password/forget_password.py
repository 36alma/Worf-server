from untils import Emailcheck
from models import user_model, forget_password_tokens_model
from core import passwordmanger, UserNotFoundError, AuthenticationError
from db.session import SessionLocal
from schemas.IN import UserForgetPassword
from core import logger
from conf.notifiers.structures.auth.forget_password import ForgetPasswordNotifier
from services.notifiers.Main.notifiers import Notifiers
import asyncio
class Auth_Forget_Password_Class():
    def __new__(cls,ip:str,user:UserForgetPassword):
        user_email_valid = Emailcheck(user.email)
        if user_email_valid:
            with SessionLocal() as session:
                db_user_id = session.query(user_model.User.id).filter(user_model.User.email == user.email).first()
            if db_user_id:
                with SessionLocal() as session:
                    new_token = forget_password_tokens_model.ForgetPasswordToken(user_id=db_user_id[0][0],token=passwordmanger.GenerateToken(),expires_at=passwordmanger.TokenExpireTime(minutes=30),used=False)
                    logger.auth(ip=ip,types="ForgetPassword",e=f"(USER_ID:{db_user_id[0][0]}) Jelszó visszaállító token létrehozva.")
                    session.add(new_token)
                    session.commit()
                    forget_password = ForgetPasswordNotifier(receiver_user_id=db_user_id[0][0],token=new_token.token)
                    notifiers = Notifiers(ip=ip,types=["mail"],message_obj=forget_password)
                    asyncio.run(notifiers())
                    logger.auth(ip=ip,types="ForgetPassword",e=f"(USER_ID:{db_user_id[0][0]}) Jelszó visszaállító email küldve.")
                    return {"message": "Jelszó visszaállító email küldve."}
            elif not db_user_id:
                raise UserNotFoundError(ip=ip,message=f"(USER_MAIL:{user.email}) A megadott email címhez nem található felhasználó.")
            else:
                raise AuthenticationError(ip=ip,message=f"(USER_MAIL:{user.email}) Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not user_email_valid:
            raise AuthenticationError(ip=ip,message=f"(USER_MAIL:{user.email}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(ip=ip,message=f"(USER_MAIL:{user.email}) Ismeretlen hiba történt az email ellenőrzése során.")