from schemas.IN import UserVerifyEmail
from core import logger,config,DatabaseError,AuthenticationError
from db.session import SessionLocal
from models import email_verification_tokens_model
import datetime
class EmailVerify():
    def __init__(self,ip:str,user:UserVerifyEmail):
        self.ip = ip
        self.user = user
    def __call__(self):
        pass

    def __check_email_token(self):
        with SessionLocal() as Session:
            db_token = Session.query(email_verification_tokens_model.EmailVerificationTokens).filter(email_verification_tokens_model.EmailVerificationTokens.token == self.user.email_verification_token).first()
            if db_token:
                if db_token.used == False:
                    if db_token.revoked == False:
                        if db_token.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                            if db_token.revoked_at == None:
                                db_token.used = True
                                db_token.used_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                                db_token.updated_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                                Session.commit()
                                return True
                            else:
                                raise AuthenticationError(ip=self.ip,message=f"(EMAIL_VERIFICATION_TOKEN:{self.user.email_verification_token}) A email verification token visszavont.")
                        else:
                            raise AuthenticationError(ip=self.ip,message=f"(EMAIL_VERIFICATION_TOKEN:{self.user.email_verification_token}) A email verification token lejárt.")
                    else:
                        raise AuthenticationError(ip=self.ip,message=f"(EMAIL_VERIFICATION_TOKEN:{self.user.email_verification_token}) A email verification token visszavont.")
                else:
                    raise AuthenticationError(ip=self.ip,message=f"(EMAIL_VERIFICATION_TOKEN:{self.user.email_verification_token}) A email verification token már használatban van.")
            else:
                raise AuthenticationError(ip=self.ip,message=f"(EMAIL_VERIFICATION_TOKEN:{self.user.email_verification_token}) A email verification token nem érvényes.")
                                



