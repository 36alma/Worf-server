from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class UserRemovedFromGroup(BaseNotifier):
    Type = "UserRemovedFromGroup"
    category = "GROUP"
    inbox_mode = True
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/user_removed_from_group"
    telegram_template_file = "user_removed_from_group.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "user_removed_from_group.html"
    mail_subject = "Csoportból eltávolítva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "user_removed_from_group.json"
    description = "User removed from group notification"

    def __init__(self, receiver_user_id: UUID | list[UUID], group_name: str) -> None:
        self.group_name = group_name
        super().__init__(receiver_user_id)
