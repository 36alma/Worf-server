from services.notifiers.inbox.actions.base import (
    ACTION_OPEN,
    STATUS_COMPLETED,
    STATUS_EXPIRED,
    STATUS_FORBIDDEN,
    STATUS_PENDING,
    ActionState,
    CachedActionState,
    InboxActionHandler,
)
from services.notifiers.inbox.actions.event_invitation import EventInvitationAction

# action_kind -> kezelő. Új akciótípus (pl. jegyzőkönyv-tanúszavazás) itt regisztrálandó.
ACTION_HANDLERS: dict[str, InboxActionHandler] = {
    EventInvitationAction.kind: EventInvitationAction(),
}

__all__ = [
    "ACTION_HANDLERS",
    "ACTION_OPEN",
    "STATUS_COMPLETED",
    "STATUS_EXPIRED",
    "STATUS_FORBIDDEN",
    "STATUS_PENDING",
    "ActionState",
    "CachedActionState",
    "EventInvitationAction",
    "InboxActionHandler",
]
