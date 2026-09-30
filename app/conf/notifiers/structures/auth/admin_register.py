from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class AdminRegisterNotifier(BaseNotifier):
    Type = "AdminRegisterNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "admin_register.html"
    mail_subject = "Adminisztrátori regisztráció"
    push_mode = False
    description = "Admin register notification"

    def __init__(self, receiver_user_id: UUID |
                 list[UUID], fullname: str, email: str, password: str) -> None:
        self.fullname = fullname
        self.email = email
        self.password = password
        super().__init__(receiver_user_id)
