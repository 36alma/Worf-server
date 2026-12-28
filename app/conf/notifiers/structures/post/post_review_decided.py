from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class PostReviewDecided(BaseNotifier):
    """A bejegyzés jóváhagyásáról/elutasításáról a szerzőnek (push + inbox). Az indoklás nem kerül bele."""
    Type = "PostReviewDecided"
    category = "POST"
    inbox_mode = True
    members_only = True
    telegram_mode = False
    mail_mode = False
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POST/"
    push_template_file = "post_review_decided.json"
    description = "Post review decision notification"

    def __init__(self, receiver_user_id: UUID | list[UUID], post_title: str, approved: bool) -> None:
        self.post_title = post_title
        self.approved = approved
        super().__init__(receiver_user_id)
