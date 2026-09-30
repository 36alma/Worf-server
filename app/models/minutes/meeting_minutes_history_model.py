import datetime
from enum import Enum
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Text, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingMinutesHistoryActionType(Enum):
    CREATED = "CREATED"
    FIELD_CHANGED = "FIELD_CHANGED"
    AGENDA_ITEM_ADDED = "AGENDA_ITEM_ADDED"
    AGENDA_ITEM_MODIFIED = "AGENDA_ITEM_MODIFIED"
    AGENDA_ITEM_REMOVED = "AGENDA_ITEM_REMOVED"
    PARTICIPANT_ADDED = "PARTICIPANT_ADDED"
    PARTICIPANT_MODIFIED = "PARTICIPANT_MODIFIED"
    PARTICIPANT_REMOVED = "PARTICIPANT_REMOVED"
    ATTACHMENT_ADDED = "ATTACHMENT_ADDED"
    ATTACHMENT_REMOVED = "ATTACHMENT_REMOVED"
    FINALIZED = "FINALIZED"
    WITNESS_APPROVED = "WITNESS_APPROVED"
    WITNESS_REJECTED = "WITNESS_REJECTED"
    APPROVED = "APPROVED"
    ARCHIVED_FOR_REVISION = "ARCHIVED_FOR_REVISION"
    REVISED = "REVISED"
    RESTORED = "RESTORED"
    RECALLED = "RECALLED"
    DELETED = "DELETED"
    ARCHIVED = "ARCHIVED"
    UNARCHIVED = "UNARCHIVED"
    UNDELETED = "UNDELETED"
    PURGED = "PURGED"


class MeetingMinutesHistory(Base):
    __tablename__ = "meeting_minutes_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    # SET NULL (nem CASCADE): a törlési audit-sornak túl kell élnie a szülő
    # (DRAFT állapotú) jegyzőkönyv tényleges törlését.
    minutes_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_minutes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_type: Mapped[MeetingMinutesHistoryActionType] = mapped_column(
        SqlEnum(MeetingMinutesHistoryActionType, name="meeting_minutes_history_action_type"),
        nullable=False,
        index=True,
    )
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now(), index=True)
