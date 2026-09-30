from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class LoginNotifier(BaseNotifier):
    Type = "LoginNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/AUTH/login"
    telegram_template_file = "login.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "login.html"
    mail_subject = "Új belépés"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "login.json"
    description = "Login notification"

    def __init__(self, recipients_id: UUID, username: str, ip: str, device: str, date: str,
                 location: str | None = None):
        self.receiver_user_id = recipients_id
        self.username = username
        self.ip = ip
        self.device = device
        self.date = date
        self.location = location or "Ismeretlen"
        super().__init__(recipients_id)
