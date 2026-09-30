from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class UserMentionedInMinutes(BaseNotifier):
    Type = "UserMentionedInMinutes"
    category = "MINUTES"
    inbox_mode = True
    required_group_permission = "group.minutes.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/minutesmention"
    telegram_template_file = "minutesmention.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "minutesmention.html"
    mail_subject = "Megemlítettek egy jegyzőkönyvben"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "minutesmention.json"
    description = "User @mentioned inside a meeting minutes agenda item"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 minutes_subject: str, group_name: str, agenda_item_title: str) -> None:
        self.minutes_subject = minutes_subject
        self.group_name = group_name
        self.agenda_item_title = agenda_item_title
        super().__init__(receiver_user_id)
