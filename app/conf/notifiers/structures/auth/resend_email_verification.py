from conf.notifiers.structures.base import BaseNotifier
import datetime
from uuid import UUID

class ResendEmailVerification(BaseNotifier):
    Type = "ResendEmailVerification"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "email_verify.html"
    mail_subject = "Email cím megerősítése"
    push_mode = False
    description = "Resend email verification notification"

    def __init__(self, receiver_user_id: UUID, email_verification_token: str, expires_at: datetime.datetime) -> None:
        self.email_verification_token = email_verification_token
        self.expires_at = expires_at.strftime("%Y-%m-%d %H:%M:%S")
        super().__init__(receiver_user_id)
