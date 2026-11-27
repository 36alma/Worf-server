import datetime
from enum import Enum
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Text, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class TaskHistoryActionType(Enum):
    CREATED = "CREATED"
    STATUS_CHANGED = "STATUS_CHANGED"
    ASSIGNEE_CHANGED = "ASSIGNEE_CHANGED"
    REPORTER_CHANGED = "REPORTER_CHANGED"
    SUMMARY_CHANGED = "SUMMARY_CHANGED"
    DESCRIPTION_CHANGED = "DESCRIPTION_CHANGED"
    TYPE_CHANGED = "TYPE_CHANGED"
    PRIORITY_CHANGED = "PRIORITY_CHANGED"
    STORY_POINTS_CHANGED = "STORY_POINTS_CHANGED"
    DUE_AT_CHANGED = "DUE_AT_CHANGED"
    STARTED_AT_CHANGED = "STARTED_AT_CHANGED"
    COMPLETED_AT_CHANGED = "COMPLETED_AT_CHANGED"
    ARCHIVE_CHANGED = "ARCHIVE_CHANGED"
    SPRINT_CHANGED = "SPRINT_CHANGED"
    PARENT_CHANGED = "PARENT_CHANGED"


class TaskHistory(Base):
    __tablename__ = "task_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("task.id", ondelete="CASCADE"),
        nullable=False,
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
    action_type: Mapped[TaskHistoryActionType] = mapped_column(
        SqlEnum(TaskHistoryActionType, name="task_history_action_type"),
        nullable=False,
        index=True,
    )
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now(), index=True)
