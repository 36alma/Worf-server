from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class PostReviewRequested(BaseNotifier):
    """Új bejegyzés vár jóváhagyásra: a bírálóknak (push + inbox)."""
    Type = "PostReviewRequested"
    category = "POST"
    inbox_mode = True
    members_only = True
    telegram_mode = False
    mail_mode = False
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POST/"
    push_template_file = "post_review_requested.json"
    description = "Post waiting for review notification"

    def __init__(self, receiver_user_id: UUID | list[UUID], post_title: str, author_name: str) -> None:
        self.post_title = post_title
        self.author_name = author_name
        super().__init__(receiver_user_id)
