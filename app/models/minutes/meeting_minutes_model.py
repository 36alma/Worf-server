import datetime
from enum import Enum
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingMinutesStatus(Enum):
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    ARCHIVED = "ARCHIVED"


class MeetingMinutes(Base):
    __tablename__ = "meeting_minutes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)

    # NULL = ez az 1. verzió. Egy jóváhagyott (APPROVED) jegyzőkönyv utólagos
    # módosítása mindig egy új sort hoz létre, ami erre az id-re mutat vissza -
    # az eredeti sor ARCHIVED állapotba kerül, de megmarad (jogi rekord).
    root_minutes_id: Mapped[uuid.UUID | None] = mapped_column(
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
    calendar_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_calendar_event.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    meeting_date: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)

    minute_taker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    status: Mapped[MeetingMinutesStatus] = mapped_column(
        SqlEnum(MeetingMinutesStatus, name="meeting_minutes_status"),
        nullable=False,
        default=MeetingMinutesStatus.DRAFT,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)

    # Felhasználói archiválás (visszafordítható jelző) - NEM azonos az ARCHIVED
    # státusszal, ami azt jelenti, hogy egy újabb verzió leváltotta a sort.
    archived_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), nullable=True, default=None, index=True)
    archived_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Soft delete (kuka): a sor a `MINUTES_TRASH_RETENTION_DAYS` napig
    # visszaállítható, utána a takarító (CleanupScheduler) végleg törli.
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), nullable=True, default=None, index=True)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
