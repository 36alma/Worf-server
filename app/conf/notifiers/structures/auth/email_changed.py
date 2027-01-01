from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class EmailChangedNotifier(BaseNotifier):
    """A RÉGI címre küldött levél visszavonó linkkel; közvetlenül a MailSend küldi."""
    Type = "EmailChangedNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "email_changed.html"
    mail_subject = "A fiókod e-mail-címe megváltozott"
    push_mode = False
    description = "Email address of the account changed"

    def __init__(self, receiver_user_id: UUID, url: str):
        self.url = url
        super().__init__(receiver_user_id)
