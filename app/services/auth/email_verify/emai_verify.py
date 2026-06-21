from schemas.IN import UserVerifyEmail
from core import logger, config, DatabaseError, AuthenticationError, UserNotFoundError
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError
from models import email_verification_tokens_model, user_model
import datetime
from uuid import UUID
from core.logger import redact


class EmailVerify_Class():
    """
    EmailVerify_Class

    Attributes:
        ip: IP address
        user: UserVerifyEmail object
    Methods:
        __call__: Email verification token ellenőrzése és felhasználó email verified attribútumának frissítése
    Raises:
        AuthenticationError: Ha a email verification token érvénytelen
        UserNotFoundError: Ha a felhasználó nem található
        DatabaseError: Ha a database hiba történik
        IntegrityError: Ha a integrity hiba történik
    Example:
        email_verify_result = EmailVerify_Class(ip="127.0.0.1",user=UserVerifyEmail(email_verification_token="1234567890"))()
        if email_verify_result == True:
            print("Email verification successful.")
        else:
            print("Email verification failed.")
    """

    def __init__(self, ip: str, user: UserVerifyEmail):
        self.ip = ip
        self.user = user

    def __call__(self):
        user_id = self.__record_email_token()
        if user_id is not None:  # type: ignore[reportIncompatibleMethodOverride]
            if self.__update_user_email_verified(user_id) == True:
                return True

    def __record_email_token(self):
        with SessionLocal() as Session:
            db_token = Session.query(email_verification_tokens_model.EmailVerificationTokens).filter(
                email_verification_tokens_model.EmailVerificationTokens.token == self.user.email_verification_token).first()
            if db_token:
                if db_token.used == False:
                    if db_token.revoked == False:
                        if db_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                            if db_token.revoked_at is None:
                                db_token.used = True
                                db_token.used_at = datetime.datetime.now(config.Timezone_OBJ)
                                db_token.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                                Session.commit()
                                return db_token.user_id
                            else:
                                raise AuthenticationError(
                                    ip=self.ip, message=f"(EMAIL_VERIFICATION_TOKEN:{
                                        redact(
                                            self.user.email_verification_token)}) A email verification token visszavont.")  # SECURITY FIX: VULN-005
                        else:
                            raise AuthenticationError(
                                ip=self.ip, message=f"(EMAIL_VERIFICATION_TOKEN:{
                                    redact(
                                        self.user.email_verification_token)}) A email verification token lejárt.")  # SECURITY FIX: VULN-005
                    else:
                        raise AuthenticationError(
                            ip=self.ip, message=f"(EMAIL_VERIFICATION_TOKEN:{
                                redact(
                                    self.user.email_verification_token)}) A email verification token visszavont.")  # SECURITY FIX: VULN-005
                else:
                    raise AuthenticationError(
                        ip=self.ip, message=f"(EMAIL_VERIFICATION_TOKEN:{
                            redact(
                                self.user.email_verification_token)}) A email verification token már használatban van.")  # SECURITY FIX: VULN-005
            else:
                raise AuthenticationError(
                    ip=self.ip, message=f"(EMAIL_VERIFICATION_TOKEN:{
                        redact(
                            self.user.email_verification_token)}) A email verification token nem érvényes.")  # SECURITY FIX: VULN-005

    def __update_user_email_verified(self, user_id: UUID):
        with SessionLocal() as Session:
            try:
                db_user = Session.query(
                    user_model.User).filter(
                    user_model.User.id == user_id).first()
                if db_user:
                    db_user.email_verified = True
                    db_user.email_verified_at = datetime.datetime.now(config.Timezone_OBJ)
                    db_user.modified_at = datetime.datetime.now(config.Timezone_OBJ)
                    Session.commit()
                    return True
                else:
                    raise UserNotFoundError(ip=self.ip,
                                            message=f"(USER_ID:{user_id}) A user nem található.")
            except IntegrityError as e:
                Session.rollback()
                logger.debug(
                    self.ip,
                    e=f"(USER_ID:{user_id}) Nem sikerült frissíteni a user email verified attribútumát. {e}")
                raise DatabaseError(
                    ip=self.ip,
                    message=f"(USER_ID:{user_id}) Nem sikerült frissíteni a user email verified attribútumát.")
