from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TaskDueAtChanged(BaseNotifier):
    Type = "TaskDueAtChanged"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/taskdueatchanged"
    telegram_template_file = "taskdueatchanged.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "taskdueatchanged.html"
    mail_subject = "Feladat határidő változás"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "taskdueatchanged.json"
    description = "Task due date changed notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 old_due_at: str, new_due_at: str,
                 changed_by: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.old_due_at = old_due_at
        self.new_due_at = new_due_at
        self.changed_by = changed_by
        super().__init__(receiver_user_id)
