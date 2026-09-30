from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from schemas.IN.bearer import Bearer

NotificationChannelName = Literal["MAIL", "PUSH", "TELEGRAM", "INBOX"]
InboxFilter = Literal["all", "unread", "actionable", "archived"]
InboxCategory = Literal["EVENT", "TASK", "MINUTES", "POST", "GROUP", "AUTH", "SYSTEM"]
InboxActionName = Literal["ACCEPT", "DECLINE", "OPEN"]

MAX_PREFERENCE_CHANGES = 200
MAX_INBOX_IDS = 100


class NotificationPreferenceChange(BaseModel):
    """Egy kivétel be/kikapcsolása. `enabled=False` letiltja a típust a csatornán (kivétel jön létre),
    `enabled=True` visszakapcsolja (a kivétel törlődik). `group_id` nélkül minden csoportra vonatkozik."""
    model_config = ConfigDict(extra="forbid")

    notification_type: str = Field(min_length=1, max_length=64)
    channel: NotificationChannelName
    group_id: Optional[str] = Field(default=None, max_length=200)
    enabled: bool


class NotificationPreferencesGet(Bearer):
    pass


class NotificationPreferencesSet(Bearer):
    changes: list[NotificationPreferenceChange] = Field(min_length=1, max_length=MAX_PREFERENCE_CHANGES)


class NotificationPreferencesReset(Bearer):
    """Az összes kivétel törlése, vagy `group_id` esetén csak az adott csoportra vonatkozóké."""
    group_id: Optional[str] = Field(default=None, max_length=200)


class InboxList(Bearer):
    """Kurzor-lapozás: a `before` az előző válasz `next_before` értéke."""
    filter: InboxFilter = "all"
    category: Optional[InboxCategory] = None
    before: Optional[str] = Field(default=None, max_length=400)
    load_number: int = Field(default=20, ge=1, le=50)


class InboxCount(Bearer):
    pass


class InboxMarkRead(Bearer):
    """Olvasott (`read=True`) vagy olvasatlan állapot. `all=True` esetén az összes (nem törölt) elemre."""
    notification_ids: list[str] = Field(default_factory=lambda: list[str](), max_length=MAX_INBOX_IDS)
    all: bool = False
    read: bool = True


class InboxArchive(Bearer):
    notification_ids: list[str] = Field(min_length=1, max_length=MAX_INBOX_IDS)
    archived: bool = True


class InboxDelete(Bearer):
    notification_ids: list[str] = Field(min_length=1, max_length=MAX_INBOX_IDS)


class InboxAction(Bearer):
    notification_id: str = Field(min_length=1, max_length=200)
    action: InboxActionName
