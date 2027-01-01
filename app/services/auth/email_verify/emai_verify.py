from services.audit import writer as audit
from services.audit.actions import AuditAction
from schemas.IN import UserVerifyEmail
from core import config, DatabaseError, AuthenticationError, UserNotFoundError
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError
from models import email_verification_tokens_model, user_model
import datetime
import hashlib
from uuid import UUID


class EmailVerify():
    """
    EmailVerify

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
        email_verify_result = EmailVerify(ip="127.0.0.1",user=UserVerifyEmail(email_verification_token="1234567890"))()
        if email_verify_result:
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
            if self.__update_user_email_verified(user_id):
                return True

    def __record_email_token(self):
        # A táblában csak a token SHA-256 hash-e van (lásd email_send.py).
        token_hash = hashlib.sha256(self.user.email_verification_token.encode()).hexdigest()
        with SessionLocal() as Session:
            db_token = Session.query(email_verification_tokens_model.EmailVerificationTokens).filter(
                email_verification_tokens_model.EmailVerificationTokens.token == token_hash).first()
            if db_token:
                if not db_token.used:
                    if not db_token.revoked:
                        if db_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                            if db_token.revoked_at is None:
                                db_token.used = True
                                db_token.used_at = datetime.datetime.now(config.Timezone_OBJ)
                                db_token.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                                Session.commit()
                                return db_token.user_id
                            else:
                                raise AuthenticationError(
                                    message="A email verification token visszavont.", extra={"types":"EmailVerify","EmailVerifyTokenID":db_token.id}, ip=self.ip)
                        else:
                            raise AuthenticationError(
                                message="A email verification token lejárt.", extra={"types":"EmailVerify","EmailVerifyTokenID":db_token.id}, ip=self.ip)
                    else:
                        raise AuthenticationError(
                            message="A email verification token visszavont.", extra={"types":"EmailVerify","EmailVerifyTokenID":db_token.id}, ip=self.ip)
                else:
                    raise AuthenticationError(
                        message="A email verification token már használatban van.", extra={"types":"EmailVerify","EmailVerifyTokenID":db_token.id}, ip=self.ip)
            else:
                raise AuthenticationError(
                    message="A email verification token nem érvényes.", extra={"types":"EmailVerify"}, ip=self.ip)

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
                    audit.record(Session, AuditAction.AUTH_EMAIL_VERIFIED, actor=user_id, target=user_id)
                    Session.commit()
                    return True
                else:
                    raise UserNotFoundError(message="A user nem található.", extra={}, ip=self.ip)
            except IntegrityError as e:
                Session.rollback()
                raise DatabaseError(
                    message="Nem sikerült frissíteni a user email verified attribútumát.",
                    extra={"error_type": type(e).__name__}, ip=self.ip)
