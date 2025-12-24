from conf.notifiers.structures.base import BaseNotifier
class ResetPassword(BaseNotifier):
    Type = "RESETPASSWORD"
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "reset_password.html"
    mail_subject = "Jelszó visszaállítás"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "reset_password.json"
    description = "Reset password notification"

    def __init__(self,receiver_user_id:str,token:str,fullname:str,email:str) -> None:
        self.receiver_user_id = receiver_user_id
        self.token = token
        self.fullname = fullname
        self.email = email
        super().__init__(receiver_user_id)