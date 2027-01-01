from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class AdminAccountChangeNotifier(BaseNotifier):
    Type = "AdminAccountChangeNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "admin_account_change.html"
    mail_subject = "Biztonsági változás a fiókodban"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "admin_account_change.json"
    description = "Security change made by an administrator"

    def __init__(self, receiver_user_id: UUID, change: str):
        self.change = change
        super().__init__(receiver_user_id)
