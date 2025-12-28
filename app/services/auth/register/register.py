from utils import fullnamecheck,emailcheck, usernamecreate
from schemas.IN import User
from core import passwordmanger, AuthenticationError, logger, config
from db.session import SessionLocal
from models import user_model
from services.notifiers import Notifiers
from conf.notifiers.structures.auth.email_verify import EmailVerify
import base64
import secrets
import datetime
import hashlib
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
                password=self.__hash_password(),
                email_verification_token=hashlib.sha256(self.__generate_email_verification_token().encode()).hexdigest(),
                email_verification_token_expires_at=(datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)).timestamp(),
                email_verified=False,
            )
            session.add(new_user)
            session.commit()
            self.new_user_id = new_user.id

    def __create_username(self):
        return usernamecreate.UserNameCreate(self.user.fullname).username

    def __hash_password(self):
        return passwordmanger.Hasher(self.user.password)

    def __generate_email_verification_token(self):
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")