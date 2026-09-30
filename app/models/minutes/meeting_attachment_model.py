import datetime
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Index, String, UUID, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingAttachment(Base):
    __tablename__ = "meeting_attachment"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    minutes_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_minutes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # RESTRICT: lásd Files.folder_id kommentjét - a fájltörlés alkalmazás-szintű
    # (soft-delete), egy DB-szintű CASCADE némán elárvítaná ezt a csatolást.
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("files.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    label: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    # Az exportált PDF-nél a renderelt HTML SHA-256 lenyomata (idempotens export); egyébként NULL.
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    __table_args__ = (
        Index("ux_meeting_attachment_minutes_file", "minutes_id", "file_id", unique=True),
        Index("ix_meeting_attachment_minutes_content_hash", "minutes_id", "content_hash"),
    )
