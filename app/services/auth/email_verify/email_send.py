from core import config,logger,MissingPrerequisites,FileAccessError
from conf.notifiers.structures.auth.email_verify import EmailVerify
import pathlib
from services.notifiers import Notifiers
class EmailSend():
    def __init__(self,ip:str,user_id:str,message_obj:EmailVerify):
        self.ip = ip
        self.user_id = user_id
        self.message_obj = message_obj

    def __call__(self):
       if self.__checkpath(root=self.message_obj.mail_template_root,filename=self.message_obj.mail_template_file):
           self.raw_token = self.__generate_emal_token()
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
            new_token = email_verification_tokens_model.EmailVerificationTokens(user_id=self.user_id,token=hashlib.sha256(self.raw_token.encode()).hexdigest(),expires_at=self.expires_at)
            Session.add(new_token)
            Session.commit()
            return new_token.id
    def __generate_email_notifier(self):
        email_notifier = EmailVerify(receiver_user_id=self.user_id,email_verification_token=self.code,expires_at=self.expires_at)
        return email_notifier