from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier


def _choice_rule(allow_multiple: bool, max_choices: int | None) -> str:
    if not allow_multiple:
        return "egy opció"
    if max_choices is None:
        return "tetszőleges számú opció"
    return f"legfeljebb {max_choices} opció"


class PollActivated(BaseNotifier):
    Type = "PollActivated"
    category = "GROUP"
    user_configurable = True
    inbox_mode = True
    required_group_permission = "group.poll.vote"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/POLL/pollactivated"
    telegram_template_file = "pollactivated.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/POLL"
    mail_template_file = "pollactivated.html"
    mail_subject = "Új szavazás indult"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POLL"
    push_template_file = "pollactivated.json"
    description = "New poll activated in the group, members can vote"

    def __init__(self, receiver_user_id: UUID | list[UUID], question: str, group_name: str,
                 allow_multiple: bool, max_choices: int | None, is_anonymous: bool) -> None:
        self.question = question
        self.group_name = group_name
        self.choice_rule = _choice_rule(allow_multiple, max_choices)
        self.anonymity = "anonim" if is_anonymous else "nem anonim"
        super().__init__(receiver_user_id)
