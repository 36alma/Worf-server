from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class PostCommentCreated(BaseNotifier):
    """Új hozzászólás a bejegyzés szerzőjének, illetve válasznál a hozzászólás szerzőjének.
    A hozzászólás szövege szándékosan nem kerül az értesítésbe."""
    Type = "PostCommentCreated"
    category = "POST"
    inbox_mode = True
    members_only = True
    telegram_mode = False
    mail_mode = False
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POST/"
    push_template_file = "post_comment_created.json"
    description = "New comment on a post notification"

    def __init__(
        self,
        receiver_user_id: UUID | list[UUID],
        post_title: str,
        commenter_name: str,
        is_reply: bool,
    ) -> None:
        self.post_title = post_title
        self.commenter_name = commenter_name
        self.is_reply = is_reply
        super().__init__(receiver_user_id)
