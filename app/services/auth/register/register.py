from utils import Fullnamecheck,Emailcheck, UserNameCreate
from schemas.IN import User
from core import passwordmanger, AuthenticationError, logger, config
from db.session import SessionLocal
from models import email_verification_tokens_model, user_model
from services.notifiers import Notifiers
from conf.notifiers.structures.auth.email_verify import EmailVerify
from services.auth.auth_utils import PasswordPolicy
import base64
import secrets
import datetime
import hashlib
from typing import Any
class Auth_Register_Class():
    """
    User registration service that validates input, enforces password policy, ensures email uniqueness, creates the user, and dispatches verification metadata.

    Example:
        >>> Auth_Register_Class(ip="127.0.0.1", user=User(fullname="Jane Doe", email="jane@example.com", password="S3cure!"))()
        {'message': 'Felhasználó regisztrálva.'}

    Raises:
        AuthenticationError: If full name is invalid, email format is invalid, password policy fails, or other registration validation errors occur.

    Returns:
        dict: Success or error payload; on success includes a confirmation message, on failure may include status_code and errors.
    """
    def __init__(self,ip:str,user:User):
        self.ip = ip
        self.user = user
    def __call__(self) -> dict[str,Any]:
        fullname_valid = Fullnamecheck(self.user.fullname)
        email_valid = Emailcheck(self.user.email)
        password_policy = self.__password_policy()
        email_unique = self.__email_unique()
        if password_policy == True:
            if email_unique == True:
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
            else:
                logger.auth(ip=self.ip,types="Register",e=f"(EMAIL:{self.user.email}) A megadott email cím már használatban van.")
                return {"message": "A megadott email cím már használatban van.", "status_code": 400}
        else:
            logger.auth(ip=self.ip,types="Register",e=f"(CLIENT_ID:{self.user.client_id}) A megadott jelszó nem felel meg a jelszópolitikának.")
            return {"message": "A megadott jelszó nem felel meg a jelszópolitikának.", "errors": password_policy, "status_code": 400}

    def __password_policy(self) -> bool|list[str]:
        if PasswordPolicy(self.user.password) == []:
            return True
        else:
            return PasswordPolicy(self.user.password)
    def __record_user(self):            
        with SessionLocal() as session:
            new_user = user_model.User(
                full_name=self.user.fullname,
                email=self.user.email,
                username=self.__create_username(),
                password=self.__hash_password(),
                email_verified=False,
            )

            session.add(new_user)
            session.commit()
            self.new_user_id = new_user.id
            self.email_verification_token  = self.__generate_email_verification_token().encode()
            email_verification_token_expires_at = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)
            new_email_verification_token = email_verification_tokens_model.EmailVerificationTokens(
                user_id = self.new_user_id,
                token=hashlib.sha256(self.email_verification_token).hexdigest(),
                expires_at=email_verification_token_expires_at,
            )
            session.add(new_email_verification_token)
            session.commit()

    def __create_username(self):
        return UserNameCreate(self.user.fullname)()

    def __hash_password(self):
        return passwordmanger.Hasher(self.user.password)

    def __generate_email_verification_token(self):
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")

    def __email_unique(self) -> bool:
        with SessionLocal() as session:
            email_unique = session.query(user_model.User).filter(user_model.User.email == self.user.email).first()
            if email_unique:
                return False
            else:
                return True