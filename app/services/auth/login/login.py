from core import logger, AuthenticationError,UserNotFoundError,InvalidTokenError,InvalidCredentialsError,passwordmanger
from schemas.IN import UserLogin
from models import user_model
from db.session import SessionLocal 
from utils import emailcheck,passwordcheck
from models.user_model import Totp_Type
from services.auth.totp import totpcheck
import secrets
class Auth_Login_Class():
    def __new__(cls,ip:str,user:UserLogin):    
        email_valid = emailcheck.Emailcheck(user.email)
        if email_valid:
            with SessionLocal() as Session:
                db_user = Session.query(user_model.User).filter(user_model.User.email == user.email).first()
            if db_user:
                password_vaild = passwordcheck.PasswordCheck(ip=ip,id=db_user.id,passwordhash=passwordmanger.Hasher(user.password))
                if password_vaild:
                    if db_user.is_2fa_enable == True:
                        if db_user.totp_type == Totp_Type.TOTP:
                            return
                    #TODO KÜLÖN CLASSS KELL IDE!!!! AMI EZZEK VANNAK
                        # TODO 1. Email értesítés
                        # TODO 2. MOBILOS értesítés
                            # TODO 2a> telegram
                            # TODO 2b> mobilapp
                        # TODO 3. Eszköz elmetéses
                        # TODO 4. REFRESH TOKEN és Access token generálása ÉS AKKOR RETURN
                    pass
                elif not password_vaild:
                    raise InvalidCredentialsError(ip=ip,message=f"(USER_ID:{db_user.id}) Érvénytelen jelszó.")
                else:
                    raise AuthenticationError(ip=ip,message=f"(USER_EMAIL:{user.email})Ismeretlen hiba történt a jelszó ellenőrzése során.")
            elif not db_user:
                raise UserNotFoundError(ip=ip,message=f"(USER_EMAIL:{user.email}) A megadott email címhez nem található felhasználó.")
            else:
                raise AuthenticationError(ip=ip,message=f"(USER_EMAIL:{user.email}) Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not email_valid:
            raise AuthenticationError(ip=ip,message=f"(CLIENT_ID:{user.client_id}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(ip=ip,message=f"(CLIENT_ID:{user.client_id}) Ismeretlen hiba történt az email ellenőrzése során.")

    
    def __email_validation(self,user:UserLogin):
        return emailcheck.Emailcheck(user.email)
        
