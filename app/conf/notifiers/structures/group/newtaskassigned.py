from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class NewTaskAssigned(BaseNotifier):
    Type = "NewTaskAssigned"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/newtaskassigned"
    telegram_template_file = "newtaskassigned.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "newtaskassigned.html"
    mail_subject = "Új feladat hozzárendelve"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "newtaskassigned.json"
    description = "New task assigned notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 reporter_name: str, task_priority: str,
                 task_due_at: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.reporter_name = reporter_name
        self.task_priority = task_priority
        self.task_due_at = task_due_at
        super().__init__(receiver_user_id)
