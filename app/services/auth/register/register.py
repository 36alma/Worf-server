from untils import fullnamecheck,emailcheck, usernamecreate
from schemas.IN import User
from core import passwordmanger, AuthenticationError
from db.session import SessionLocal
from models import user_model
from core import logger
class Auth_Register_Class():
    def __init__(self,ip:str,user:User):
        self.ip = ip
        self.user = user
    def __call__(self):
        fullname_valid = fullnamecheck.Fullnamecheck(self.user.fullname)
        email_valid = emailcheck.Emailcheck(self.user.email)
        if fullname_valid and email_valid:
            self.__record_user()
            logger.auth(ip=self.ip,types="Register",e=f"(USER_ID:{self.new_user_id}) Felhasználó regisztrálva.")
            return {"message": "Felhasználó regisztrálva."}
        elif not fullname_valid:
            raise AuthenticationError(ip=self.ip,message=f"(FULLNAME:{self.user.fullname}) A megadott teljes név nem érvényes.")
        elif not email_valid:
            raise AuthenticationError(ip=self.ip,message=f"(EMAIL:{self.user.email}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(ip=self.ip,message=f"(FULLNAME:{self.user.fullname},EMAIL:{self.user.email}) Ismeretlen hiba történt a regisztráció során.")

    def __record_user(self):            
        with SessionLocal() as session:
            new_user = user_model.User(
                full_name=self.user.fullname,
                email=self.user.email,
                username=self.__create_username(),
                password=self.__hash_password()
            )
            session.add(new_user)
            session.commit()
            self.new_user_id = new_user.id

    def __create_username(self):
        return usernamecreate.UserNameCreate(self.user.fullname).username

    def __hash_password(self):
        return passwordmanger.Hasher(self.user.password)