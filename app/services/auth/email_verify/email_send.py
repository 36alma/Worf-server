from sqlalchemy.exc import IntegrityError
from core import config, logger, MissingPrerequisites, FileAccessError, DatabaseError
from conf.notifiers.structures.auth.email_verify import EmailVerify
from conf.notifiers.structures.auth.resend_email_verification import ResendEmailVerification
import pathlib
from services.notifiers import Notifiers
from db.session import SessionLocal
from models import email_verification_tokens_model, user_model
import base64
import secrets
import hashlib
import datetime
import asyncio
from uuid import UUID


class EmailSend_Class():
    """
    Email token generálása, rögzítése a database-be és email küldése.

    Attributes:
        ip: IP cím
        user_id: Felhasználó azonosító
        message_obj: EmailVerify objektum

    Methods:
        __call__: Email token generálása, rögzítése a database-be és email küldése.

    Raises:
        MissingPrerequisites: Ha a mail sablon nem található.
        FileAccessError: Ha a mail sablon nem érhető el.
        DatabaseError: Ha a mail token nem sikerült rögzíteni a database-be.
        NotifierError: Ha a mail küldése nem sikerült.

    Example:
        email_send_result = EmailSend_Class(ip="127.0.0.1",user_id="1234567890")()
        if email_send_result:
            print("Email küldése sikeres.")
        else:
            print("Email küldése sikertelen.")
    """

    def __init__(self, ip: str, user_id: UUID):
        self.ip = ip
        self.user_id = user_id

    def __call__(self) -> bool | None | dict[str, str]:
        email_active_state = self.__check_email_is_active()
        if not email_active_state:
            self.raw_token = self.__generate_emal_token()
            self.expires_at = self.__generate_expires_at()
            self.__record_email_token_db()
            email_notifier = self.__generate_email_notifier()
            if self.__checkpath(root=email_notifier.mail_template_root,
                                filename=email_notifier.mail_template_file):
                asyncio.run(Notifiers(self.ip, types=["mail"], message_obj=email_notifier)())
                return True
            else:
                raise MissingPrerequisites(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) Email cím megerősítése nem sikerült.")
        else:
            if email_active_state:
                return {
                    "status": "already_verified",
                    "code": "EMAIL_ALREADY_VERIFIED",
                    "message": "Az email már aktiválva van."
                }
            return {
                "status": "unknown",
                "code": "USER_NOT_FOUND_OR_INACTIVE",
                "message": "A felhasználó nem található vagy nem aktív."
            }

    def __checkpath(self, root: str | None, filename: str | None):
        if root is not None and filename is not None and root != "" and filename != "":
            file_path = pathlib.Path(root) / filename
            if file_path.exists():
                return True
            else:
                raise FileAccessError(
                    message=f"(USER_ID:{
                        self.user_id}) Mail sablonfájl nem érhető el. {root}/{filename}",
                    ip=self.ip)
        else:
            raise MissingPrerequisites(
                ip=self.ip, message=f"(USER_ID:{
                    self.user_id}) Email cím megerősítése nem sikerült.")

    def __generate_emal_token(self):
        raw_token = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
        return raw_token

    def __generate_expires_at(self):
        return (datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10))

    def __record_email_token_db(self):
        self.is_resend = False
        with SessionLocal() as Session:
            try:
                old_token = Session.query(email_verification_tokens_model.EmailVerificationTokens).filter(
                    email_verification_tokens_model.EmailVerificationTokens.user_id == self.user_id).first()
                if old_token:
                    self.is_resend = True
                    old_token.revoked = True
                    old_token.revoked_at = datetime.datetime.now(config.Timezone_OBJ)
                    old_token.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                    Session.commit()
                try:
                    new_token = email_verification_tokens_model.EmailVerificationTokens(
                        user_id=self.user_id, token=hashlib.sha256(
                            self.raw_token.encode()).hexdigest(), expires_at=self.expires_at)
                    Session.add(new_token)
                    Session.commit()
                    return new_token.id
                except IntegrityError as e:
                    Session.rollback()
                    logger.debug(
                        self.ip, e=f"(USER_ID:{
                            self.user_id}) Nem sikerült rögzíteni az új email tokenet. {e}")
                    raise DatabaseError(
                        ip=self.ip, message=f"(USER_ID:{
                            self.user_id}) Új email token rögzítése nem sikerült.")
            except IntegrityError as e:
                Session.rollback()
                logger.debug(
                    self.ip, e=f"(USER_ID:{
                        self.user_id}) Nem sikerült visszavonni a régi email tokenet. {e}")
                raise DatabaseError(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) Régi email token visszavonása nem sikerült vagy")

    def __generate_email_notifier(self):
        if self.is_resend:
            email_notifier = ResendEmailVerification(
                receiver_user_id=self.user_id,
                email_verification_token=self.raw_token,
                expires_at=self.expires_at)
        else:
            email_notifier = EmailVerify(
                receiver_user_id=self.user_id,
                email_verification_token=self.raw_token,
                expires_at=self.expires_at)
        return email_notifier

    def __check_email_is_active(self):
        with SessionLocal() as Session:
            db_user = Session.query(
                user_model.User).filter(
                user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active:
                    if not db_user.email_verified:
                        return False
                    else:
                        return True
