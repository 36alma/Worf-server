from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class EventModified(BaseNotifier):
    Type = "EventModified"
    category = "EVENT"
    inbox_mode = True
    required_group_permission = "group.calendar.event.read"
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/EVENT/"
    telegram_template_file = "event_modified.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/EVENT/"
    mail_template_file = "event_modified.html"
    mail_subject = "Esemény módosítva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/EVENT/"
    push_template_file = "event_modified.json"
    description = "Event modified notification"

    def __init__(
        self,
        receiver_user_id: UUID | list[UUID],
        event_title: str,
        fullname: str,
        event_location: str | None = None,
        calendar_name: str | None = None,
    ) -> None:
        self.event_title = event_title
        self.fullname = fullname
        self.event_location = event_location
        self.calendar_name = calendar_name
        super().__init__(receiver_user_id)
