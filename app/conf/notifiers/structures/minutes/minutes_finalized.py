from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class MinutesFinalized(BaseNotifier):
    Type = "MinutesFinalized"
    category = "MINUTES"
    inbox_mode = True
    required_group_permission = "group.minutes.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/minutesfinalized"
    telegram_template_file = "minutesfinalized.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "minutesfinalized.html"
    mail_subject = "Jegyzőkönyv hitelesítésre vár"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "minutesfinalized.json"
    description = "Meeting minutes finalized, awaiting witness approval"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 minutes_subject: str, group_name: str, meeting_date: str) -> None:
        self.minutes_subject = minutes_subject
        self.group_name = group_name
        self.meeting_date = meeting_date
        super().__init__(receiver_user_id)
