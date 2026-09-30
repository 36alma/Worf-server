from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class MinutesRejected(BaseNotifier):
    Type = "MinutesRejected"
    category = "MINUTES"
    inbox_mode = True
    required_group_permission = "group.minutes.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/minutesrejected"
    telegram_template_file = "minutesrejected.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "minutesrejected.html"
    mail_subject = "Jegyzőkönyv elutasítva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "minutesrejected.json"
    description = "Meeting minutes rejected by a witness"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 minutes_subject: str, group_name: str, rejection_reason: str) -> None:
        self.minutes_subject = minutes_subject
        self.group_name = group_name
        self.rejection_reason = rejection_reason
        super().__init__(receiver_user_id)
