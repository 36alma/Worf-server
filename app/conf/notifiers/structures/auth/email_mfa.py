from conf.notifiers.structures.base import BaseNotifier
import datetime
from core import config
class EmailMFA(BaseNotifier):
    Type = "EMAIL_MFA"
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "email_mfa.html"
    mail_subject = "Email MFA"
    push_mode = False
    description = "Email MFA notification"

    def __init__(self,receiver_user_id:str,email_code:str,expires_at:float) -> None:
        self.email_code = email_code
        self.expires_at = datetime.datetime.fromtimestamp(expires_at,config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")
        super().__init__(receiver_user_id)