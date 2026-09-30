from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TaskNewComment(BaseNotifier):
    Type = "TaskNewComment"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/tasknewcomment"
    telegram_template_file = "tasknewcomment.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "tasknewcomment.html"
    mail_subject = "Új hozzászólás a feladathoz"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "tasknewcomment.json"
    description = "New task comment notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 comment_author: str, comment_text: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.comment_author = comment_author
        self.comment_text = comment_text
        super().__init__(receiver_user_id)
