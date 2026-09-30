from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class EventInvitationReceived(BaseNotifier):
    Type = "EventInvitationReceived"
    category = "EVENT"
    inbox_mode = True
    required_group_permission = "group.calendar.event.read"
    action_kind = "EVENT_INVITATION"
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/EVENT/"
    telegram_template_file = "event_invitation_received.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/EVENT/"
    mail_template_file = "event_invitation_received.html"
    mail_subject = "Meghívás egy eseményre"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/EVENT/"
    push_template_file = "event_invitation_received.json"
    description = "Event invitation received notification"

    def __init__(
        self,
        receiver_user_id: UUID | list[UUID],
        event_title: str,
        event_date: str,
        group_name: str,
        inviter_name: str,
        event_location: str | None = None,
    ) -> None:
        self.event_title = event_title
        self.event_date = event_date
        self.group_name = group_name
        self.inviter_name = inviter_name
        self.event_location = event_location
        super().__init__(receiver_user_id)
