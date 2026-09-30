from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class EventDateModified(BaseNotifier):
    Type = "EventDateModified"
    category = "EVENT"
    inbox_mode = True
    required_group_permission = "group.calendar.event.read"
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/EVENT/"
    telegram_template_file = "event_date_modified.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/EVENT/"
    mail_template_file = "event_date_modified.html"
    mail_subject = "Esemény dátum módosítva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/EVENT/"
    push_template_file = "event_date_modified.json"
    description = "Event date modified notification"

    def __init__(
        self,
        receiver_user_id: UUID | list[UUID],
        event_title: str,
        old_date: str,
        new_date: str,
        fullname: str,
        event_location: str | None = None,
    ) -> None:
        self.event_title = event_title
        self.old_date = old_date
        self.new_date = new_date
        self.fullname = fullname
        self.event_location = event_location
        super().__init__(receiver_user_id)
