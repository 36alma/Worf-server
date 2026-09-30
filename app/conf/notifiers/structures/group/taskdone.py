from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TaskDone(BaseNotifier):
    Type = "TaskDone"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/taskdone"
    telegram_template_file = "taskdone.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "taskdone.html"
    mail_subject = "Feladat befejezve"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "taskdone.json"
    description = "Task completed notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 completed_by: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.completed_by = completed_by
        super().__init__(receiver_user_id)
