from core import passwordmanger,AuthenticationError,UserNotFoundError,InvalidCredentialsError,InvalidTokenError, logger
from fastapi import APIRouter
from schemas import User,UserLogin,UserForgetPassword,UserForgetPassword_SP
from models import forget_password_tokens_model, user_model 
from db.session import SessionLocal
import re 
import datetime
app = APIRouter(prefix="/v1/auth", tags=["Auth"])
class Auth_Api():

    def __init__(self) -> None:
        self.__registerRouter__()
        logger.debug("Auth_Api initialized")

    def __registerRouter__(self):
        @app.post("/login")
        def login(user:UserLogin): # pyright: ignore[reportUnusedFunction]
            return self.login_user(user)
        @app.post("/register") # pyright: ignore[reportUnusedFunction]
        def register(user:User): # pyright: ignore[reportUnusedFunction]
            return self.create_user(user)
        @app.post("/forget-password") 
        def forget_password(user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
            return self.forget_password(user)
        @app.post("/reset-password/{user.token}") 
        def reset_password(user:UserForgetPassword_SP): # pyright: ignore[reportUnusedFunction]
            return self.reset_password(user)
    def create_user(self,user:User): # pyright: ignore[reportUnusedFunction]
        fullname_valid = self.__fullnamecheck__(user.fullname)
        email_valid = self.__emailcheck__(user.email)
        if fullname_valid and email_valid:
            username = self.__usernamecreate__(user.fullname)
            hashed_password = passwordmanger.Hasher(user.password)
            with SessionLocal() as session:
                new_user = user_model.User(
                    full_name=user.fullname,
                    email=user.email,
                    username=username,
                    password=hashed_password
                )
                session.add(new_user)
                session.commit()
        elif not fullname_valid:
            raise AuthenticationError("A megadott teljes név nem érvényes.")
        elif not email_valid:
            raise AuthenticationError("A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError("Ismeretlen hiba történt a regisztráció során.")
     
    def login_user(self, user:UserLogin): # pyright: ignore[reportUnusedFunction]
        email_valid = self.__emailcheck__(user.email)
        if email_valid:
            with SessionLocal() as Session:
                db_user = Session.query(user_model.User.id).filter(user_model.User.email == user.email).first()
            if db_user:
                password_vaild = self.__passwordcheck__(id=db_user[0][0],passwordhash=passwordmanger.Hasher(user.password))
                if password_vaild:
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
        
    def forget_password(self,user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
        user_email_valid = self.__emailcheck__(user.email)
        if user_email_valid:
            with SessionLocal() as session:
                db_user_id = session.query(user_model.User.id).filter(user_model.User.email == user.email).first()
            if db_user_id:
                with SessionLocal() as session:
                    new_token = forget_password_tokens_model.ForgetPasswordToken(user_id=db_user_id[0],token=passwordmanger.GenerateToken(),expires_at=passwordmanger.TokenExpireTime(minutes=30),used=False)
                    print(new_token.token)
                    # TODO Send Email with the token to the user email address
            elif not db_user_id:
                raise UserNotFoundError("A megadott email címhez nem található felhasználó.")
            else:
                raise AuthenticationError("Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not user_email_valid:
            raise AuthenticationError("A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError("Ismeretlen hiba történt az email ellenőrzése során.")
        
    def reset_password(self,user:UserForgetPassword_SP): # pyright: ignore[reportUnusedFunction]
        with SessionLocal() as session:
                db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == user.token,
                forget_password_tokens_model.ForgetPasswordToken.used == False
                ).first()
        if db_user_token:
            if datetime.datetime.now() < db_user_token.expires_at:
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
        
    def __fullnamecheck__(self,text:str) -> bool:
        if re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",text):
            return True
        elif not re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",text):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az teljes név ellenőrzése során.")
    
    def __emailcheck__(self,email:str) -> bool:
        if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return True
        elif not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az email ellenőrzése során.")
    
    def __passwordcheck__(self,id:str,passwordhash:str) -> bool:
        with SessionLocal() as session:
            db_hash = session.query(user_model.User.id).filter(user_model.User.id == id).first()
        if db_hash:
            return passwordmanger.Check(db_passsword=db_hash.password,user_password=passwordhash)
        elif not db_hash:
            raise UserNotFoundError("A felhasználó nem található a jelszó ellenőrzése során.")
        else: 
            raise AuthenticationError("Ismeretlen hiba történt a jelszó ellenőrzése során.")

    def __usernamecreate__(self,fullname:str):
        return fullname.lower().replace(" ","").strip()
    

auth = Auth_Api()
