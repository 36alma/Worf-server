"""Inbox-akciók közös alapja.

Egy akció állapotát MINDIG élőben számoljuk (listázáskor és végrehajtás előtt is): a tárolt `action_status` csak
gyorsítótár. Így egy közben megválaszolt meghívás, egy lemondott esemény vagy egy elvesztett jogosultság azonnal
érvényesül, és egy régi értesítésből sem lehet olyan műveletet indítani, amire a felhasználónak már nincs joga."""
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from models import InboxActionStatus, NotificationInboxItem

STATUS_PENDING = "PENDING"
STATUS_COMPLETED = "COMPLETED"
STATUS_EXPIRED = "EXPIRED"
# A felhasználó most nem jogosult az akcióra (pl. nincs RSVP joga). Nem tárolódik: a jog visszakapható.
STATUS_FORBIDDEN = "FORBIDDEN"

ACTION_OPEN = "OPEN"

_CACHEABLE: dict[str, InboxActionStatus] = {
    STATUS_PENDING: InboxActionStatus.PENDING,
    STATUS_COMPLETED: InboxActionStatus.COMPLETED,
    STATUS_EXPIRED: InboxActionStatus.EXPIRED,
}


@dataclass(frozen=True)
class ActionState:
    status: str
    available: tuple[str, ...] = ()
    result: str | None = None

    def cached_status(self) -> InboxActionStatus | None:
        return _CACHEABLE.get(self.status)

    def as_dict(self, kind: str) -> dict[str, Any]:
        return {"kind": kind, "status": self.status, "available": list(self.available), "result": self.result}


def CachedActionState(item: NotificationInboxItem) -> ActionState:
    """A tárolt (végleges) állapot, élő kiértékelés nélkül; csak nem-PENDING elemekhez."""
    if item.action_status == InboxActionStatus.COMPLETED:
        return ActionState(STATUS_COMPLETED, result=item.action_result)
    return ActionState(STATUS_EXPIRED)


class InboxActionHandler(Protocol):
    kind: str
    actions: tuple[str, ...]

    def evaluate(self, ip: str, item: NotificationInboxItem, user_id: UUID) -> ActionState:
        """Élő relevancia- és jogosultság-ellenőrzés; mellékhatásmentes."""
        ...

    def execute(self, ip: str, item: NotificationInboxItem, user_id: UUID, action: str) -> str:
        """Végrehajtja az akciót a domain saját kódútján, és visszaadja az eredményt (pl. ACCEPTED)."""
        ...
