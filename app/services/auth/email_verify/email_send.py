from sqlalchemy.exc import IntegrityError
from core import config,logger,MissingPrerequisites,FileAccessError,DatabaseError
from conf.notifiers.structures.auth.email_verify import EmailVerify
import pathlib
from services.notifiers import Notifiers
from db.session import SessionLocal
from models import email_verification_tokens_model
import base64
import secrets
import hashlib
import datetime
import asyncio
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
        email_send_result = EmailSend(ip="127.0.0.1",user_id="1234567890",message_obj=EmailVerify(receiver_user_id="1234567890",email_verification_token="1234567890",expires_at=1719859200))()
        if email_send_result:
            print("Email küldése sikeres.")
        else:
            print("Email küldése sikertelen.")
    """
    def __init__(self,ip:str,user_id:str,message_obj:EmailVerify):
        self.ip = ip
        self.user_id = user_id
        self.message_obj = message_obj

    def __call__(self) -> bool|None:
        if self.__checkpath(root=self.message_obj.mail_template_root,filename=self.message_obj.mail_template_file):
            self.raw_token = self.__generate_emal_token()
            self.expires_at = self.__generate_expires_at()
            self.__record_email_token_db()
            email_notifier = self.__generate_email_notifier()
            asyncio.run(Notifiers(self.ip,types=["mail"],message_obj=email_notifier)())
            return True
        else:
            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Email cím megerősítése nem sikerült.")
    
    def __checkpath(self,root:str|None,filename:str|None):
        if root != None and filename != None and root != "" and filename != "":
            file_path = pathlib.Path(root) / filename
            if file_path.exists():
                return True
            else:
                raise FileAccessError(message=f"(USER_ID:{self.user_id}) Mail sablonfájl nem érhető el. {root}/{filename}",ip=self.ip)
        else:
            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Email cím megerősítése nem sikerült.")

    def __generate_emal_token(self):
        raw_token = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
        return raw_token

    def __generate_expires_at(self):
        return (datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)).timestamp()

    def __record_email_token_db(self):
        with SessionLocal() as Session:
            try:
                old_token = Session.query(email_verification_tokens_model.EmailVerificationTokens).filter(email_verification_tokens_model.EmailVerificationTokens.user_id == self.user_id).first()
                if old_token:
                    old_token.revoked = True
                    old_token.revoked_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                    old_token.updated_at = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                    Session.commit()
                try:
                    new_token = email_verification_tokens_model.EmailVerificationTokens(user_id=self.user_id,token=hashlib.sha256(self.raw_token.encode()).hexdigest(),expires_at=self.expires_at)
                    Session.add(new_token)
                    Session.commit()
                    return new_token.id
                except IntegrityError as e:
                    Session.rollback()
                    logger.debug(self.ip,e=f"(USER_ID:{self.user_id}) Nem sikerült rögzíteni az új email tokenet. {e}")
                    raise DatabaseError(ip=self.ip,message=f"(USER_ID:{self.user_id}) Új email token rögzítése nem sikerült.")
            except IntegrityError as e:
                Session.rollback()
                logger.debug(self.ip,e=f"(USER_ID:{self.user_id}) Nem sikerült visszavonni a régi email tokenet. {e}")
                raise DatabaseError(ip=self.ip,message=f"(USER_ID:{self.user_id}) Régi email token visszavonása nem sikerült vagy")

    def __generate_email_notifier(self):
        email_notifier = EmailVerify(receiver_user_id=self.user_id,email_verification_token=self.raw_token,expires_at=self.expires_at)
        return email_notifier