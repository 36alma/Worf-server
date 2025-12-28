from schemas.IN import UserVerifyEmail
from core import logger,config,DatabaseError,AuthenticationError,UserNotFoundError
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError
from models import email_verification_tokens_model,user_model
import datetime
class EmailVerify_Class():
    def __init__(self,ip:str,user:UserVerifyEmail):
        self.ip = ip
        self.user = user
    def __call__(self):
        user_id = self.__record_email_token()
        if user_id != None: # type: ignore[reportIncompatibleMethodOverride]
            if self.__update_user_email_verified(user_id) == True:
                return True

    def __record_email_token(self):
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
                                return db_token.user_id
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
                                


    def __update_user_email_verified(self,user_id:str):
        with SessionLocal() as Session:
            try:
                db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
                if db_user:
                    db_user.email_verified = True
                    db_user.email_verified_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                    db_user.modified_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                    Session.commit()
                    return True
                else:
                    raise UserNotFoundError(ip=self.ip,message=f"(USER_ID:{user_id}) A user nem található.")
            except IntegrityError as e:
                Session.rollback()
                logger.debug(self.ip,e=f"(USER_ID:{user_id}) Nem sikerült frissíteni a user email verified attribútumát. {e}")
                raise DatabaseError(ip=self.ip,message=f"(USER_ID:{user_id}) Nem sikerült frissíteni a user email verified attribútumát.")