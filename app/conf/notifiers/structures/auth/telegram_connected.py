from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TelegramConnectedNotifier(BaseNotifier):
    Type = "TelegramConnectedNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/AUTH/telegram_connected"
    telegram_template_file = "telegram_connected.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "telegram_connected.html"
    mail_subject = "Telegram fiók összekapcsolva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "telegram_connected.json"
    description = "Telegram account connected notification"

    def __init__(self, receiver_user_id: UUID):
        super().__init__(receiver_user_id)
