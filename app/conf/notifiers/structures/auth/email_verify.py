from conf.notifiers.structures.base import BaseNotifier
import datetime
from core import config
class EmailVerify(BaseNotifier):
    Type = "EMAIL_VERIFY"
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "email_verify.html"
    mail_subject = "Email cím megerősítése"
    push_mode = False
    description = "Email Verify notification"

    def __init__(self,receiver_user_id:str,email_verification_token:str,expires_at:float) -> None:
        self.email_verification_token = email_verification_token
        self.expires_at = datetime.datetime.fromtimestamp(expires_at,config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")
        super().__init__(receiver_user_id)