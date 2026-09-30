from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class MinutesApproved(BaseNotifier):
    Type = "MinutesApproved"
    category = "MINUTES"
    inbox_mode = True
    required_group_permission = "group.minutes.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/minutesapproved"
    telegram_template_file = "minutesapproved.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "minutesapproved.html"
    mail_subject = "Jegyzőkönyv jóváhagyva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "minutesapproved.json"
    description = "Meeting minutes approved by all witnesses"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 minutes_subject: str, group_name: str) -> None:
        self.minutes_subject = minutes_subject
        self.group_name = group_name
        super().__init__(receiver_user_id)
