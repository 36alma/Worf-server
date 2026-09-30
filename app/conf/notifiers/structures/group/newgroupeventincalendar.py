from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class NewGroupEventInCalendar(BaseNotifier):
    Type = "NewGroupEventInCalendar"
    category = "EVENT"
    inbox_mode = True
    required_group_permission = "group.calendar.event.read"
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/GROUP/newgroupeventincalendar"
    telegram_template_file = "newgroupeventincalendar.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/GROUP"
    mail_template_file = "newgroupeventincalendar.html"
    mail_subject = "Új esemény a naptárban"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/GROUP"
    push_template_file = "newgroupeventincalendar.json"
    description = "New group calendar event notification"

    def __init__(self, receiver_user_id: UUID | list[UUID],
                 calendar_name: str, group_name: str,
                 event_name: str, event_date: str) -> None:
        self.calendar_name = calendar_name
        self.group_name = group_name
        self.event_name = event_name
        self.event_date = event_date
        super().__init__(receiver_user_id)
