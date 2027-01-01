from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class AccountLockedNotifier(BaseNotifier):
    Type = "AccountLockedNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "account_locked.html"
    mail_subject = "A belépés átmenetileg zárolva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "admin_account_change.json"
    description = "Login temporarily locked after failed attempts"

    def __init__(self, receiver_user_id: UUID, minutes: int):
        self.minutes = minutes
        super().__init__(receiver_user_id)
