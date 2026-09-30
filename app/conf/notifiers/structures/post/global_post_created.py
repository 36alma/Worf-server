from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class GlobalPostCreated(BaseNotifier):
    Type = "GlobalPostCreated"
    category = "POST"
    inbox_mode = True
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/POST/"
    telegram_template_file = "global_post_created.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/POST/"
    mail_template_file = "global_post_created.html"
    mail_subject = "Új globális poszt"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POST/"
    push_template_file = "global_post_created.json"
    description = "New global post created notification"

    def __init__(
        self,
        receiver_user_id: UUID | list[UUID],
        post_title: str,
        category_name: str,
        author_name: str,
    ) -> None:
        self.post_title = post_title
        self.category_name = category_name
        self.author_name = author_name
        super().__init__(receiver_user_id)
