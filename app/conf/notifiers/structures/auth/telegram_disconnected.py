from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TelegramDisconnectedNotifier(BaseNotifier):
    Type = "TelegramDisconnectedNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/AUTH/telegram_disconnected"
    telegram_template_file = "telegram_disconnected.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "telegram_disconnected.html"
    mail_subject = "Telegram fiók leválasztva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "telegram_disconnected.json"
    description = "Telegram account disconnected notification"

    def __init__(self, receiver_user_id: UUID):
        super().__init__(receiver_user_id)
