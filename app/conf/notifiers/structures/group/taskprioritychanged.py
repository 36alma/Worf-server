from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TaskPriorityChanged(BaseNotifier):
    Type = "TaskPriorityChanged"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/taskprioritychanged"
    telegram_template_file = "taskprioritychanged.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "taskprioritychanged.html"
    mail_subject = "Feladat prioritás változás"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "taskprioritychanged.json"
    description = "Task priority changed notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 old_priority: str, new_priority: str,
                 changed_by: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.old_priority = old_priority
        self.new_priority = new_priority
        self.changed_by = changed_by
        super().__init__(receiver_user_id)
