from conf.notifiers.structures.base import BaseNotifier
import datetime
from uuid import UUID


class EmailMFA(BaseNotifier):
    Type = "EmailMFA"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "email_mfa.html"
    mail_subject = "Email MFA"
    push_mode = False
    description = "Email MFA notification"

    def __init__(self, receiver_user_id: UUID, email_code: str,
                 expires_at: datetime.datetime) -> None:
        self.email_code = email_code
        self.expires_at = expires_at.strftime("%Y-%m-%d %H:%M:%S")
        super().__init__(receiver_user_id)
