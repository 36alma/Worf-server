from core import logger, AuthenticationError,UserNotFoundError,InvalidTokenError,InvalidCredentialsError,passwordmanger
from schemas import UserLogin
from models import user_model
from db.session import SessionLocal 
from utils import emailcheck,passwordcheck
class Auth_Login_Class():
    def __new__(cls,user:UserLogin):    
        email_valid = emailcheck.Emailcheck(user.email)
        if email_valid:
            with SessionLocal() as Session:
                db_user = Session.query(user_model.User.id).filter(user_model.User.email == user.email).first()
            if db_user:
                password_vaild = passwordcheck.PasswordCheck(id=db_user[0][0],passwordhash=passwordmanger.Hasher(user.password))
                if password_vaild:
                    # TODO 0. 2fa ha van
                    # TODO 1. Email értesítés
                    # TODO 2. MOBILOS értesítés
                    # TODO 2a> telegram
                    # TODO 2b> mobilapp
                    # TODO 3. Eszköz elmetéses
                    # TODO 4. REFRESH TOKEN és Access token generálása ÉS AKKOR RETURN
                    pass
                elif not password_vaild:
                    raise InvalidCredentialsError("Érvénytelen jelszó.")
                else:
                    raise AuthenticationError("Ismeretlen hiba történt a jelszó ellenőrzése során.")
            elif not db_user:
                raise UserNotFoundError("A megadott email címhez nem található felhasználó.")
            else:
                raise AuthenticationError("Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not email_valid:
            raise AuthenticationError("A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError("Ismeretlen hiba történt az email ellenőrzése során.")

    