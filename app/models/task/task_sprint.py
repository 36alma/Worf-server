import datetime
from enum import Enum
from typing import Optional
import uuid

import uuid6
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, DateTime, ForeignKey, String, Text, func
from sqlalchemy import Enum as SqlEnum


class SprintStatus(Enum):
    PLANNED = "PLANNED"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class TaskSprintModel(Base):
    __tablename__ = "task_sprint"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sprint_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sprint_goal: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default=None)
    start_date: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    end_date: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    status: Mapped[SprintStatus] = mapped_column(
        SqlEnum(SprintStatus, name="sprint_status"),
        nullable=False,
        default=SprintStatus.PLANNED,
        index=True,
    )
    closed_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
