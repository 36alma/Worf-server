from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class SecurityNoticeNotifier(BaseNotifier):
    Type = "SecurityNoticeNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "security_notice.html"
    mail_subject = "Biztonsági értesítés"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "admin_account_change.json"
    description = "Security related change on the account"

    def __init__(self, receiver_user_id: UUID, message: str):
        # a push sablon a `change` változót használja
        self.change = message
        super().__init__(receiver_user_id)
