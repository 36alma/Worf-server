from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class CreateAddUserToGroup(BaseNotifier):
    Type = "CreateAddUserToGroup"
    category = "GROUP"
    inbox_mode = True
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/createaddusertogroup/"
    telegram_template_file = "createaddusertogroup.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "createaddusertogroup.html"
    mail_subject = "Csoporthoz lett hozzáadva."
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "createaddusertogroup.json"

    def __init__(self, receiver_user_id: UUID | list[UUID], group_name: str) -> None:
        self.group_name = group_name
        super().__init__(receiver_user_id)
