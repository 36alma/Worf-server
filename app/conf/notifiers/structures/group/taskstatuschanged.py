from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class TaskStatusChanged(BaseNotifier):
    Type = "TaskStatusChanged"
    category = "TASK"
    inbox_mode = True
    required_group_permission = "group.task.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/taskstatuschanged"
    telegram_template_file = "taskstatuschanged.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "taskstatuschanged.html"
    mail_subject = "Feladat státusz változás"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "taskstatuschanged.json"
    description = "Task status changed notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 task_summary: str, group_name: str,
                 old_status: str, new_status: str,
                 changed_by: str) -> None:
        self.task_summary = task_summary
        self.group_name = group_name
        self.old_status = old_status
        self.new_status = new_status
        self.changed_by = changed_by
        super().__init__(receiver_user_id)
