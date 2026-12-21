from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


class PollClosed(BaseNotifier):
    Type = "PollClosed"
    category = "GROUP"
    user_configurable = True
    inbox_mode = True
    required_group_permission = "group.poll.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/POLL/pollclosed"
    telegram_template_file = "pollclosed.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/POLL"
    mail_template_file = "pollclosed.html"
    mail_subject = "Lezárult a szavazás"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POLL"
    push_template_file = "pollclosed.json"
    description = "Poll closed, results are available"

    def __init__(self, receiver_user_id: UUID | list[UUID], question: str, group_name: str) -> None:
        self.question = question
        self.group_name = group_name
        super().__init__(receiver_user_id)
