from conf.notifiers.structures.base import BaseNotifier
from core import config
class ForgetPasswordNotifier(BaseNotifier):
    Type = "FORGETPASSWORD"
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/forget_password"
    mail_template_file = "forget_password.html"
    mail_subject = "Jelszó visszaállító link"
    push_mode = False
    description = "Forget password notification"

    def __init__(self,receiver_user_id:str,token:str) -> None:
        self.receiver_user_id = receiver_user_id
        self.token = token
        self.url = f"{config.DOMAIN}/reset-password/{token}"
        super().__init__(receiver_user_id)
