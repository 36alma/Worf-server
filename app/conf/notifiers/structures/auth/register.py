from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class RegisterNotifier(BaseNotifier):
    Type = "RegisterNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "success_register.html"
    push_mode = False
    description = "Register notification"

    def __init__(self, receiver_user_id: UUID | list[UUID], fullname: str, email: str) -> None:
        self.fullname = fullname
        self.email = email
        super().__init__(receiver_user_id)
