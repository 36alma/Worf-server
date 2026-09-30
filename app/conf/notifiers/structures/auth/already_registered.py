from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class AlreadyRegisteredNotifier(BaseNotifier):
    Type = "AlreadyRegisteredNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    Broadcast_notification = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "already_registered.html"
    mail_subject = "WORF regisztrációs értesítés"
    push_mode = False
    description = "Already registered notification"

    def __init__(self, receiver_user_id: UUID | list[UUID], fullname: str) -> None:
        self.fullname = fullname
        super().__init__(receiver_user_id)
