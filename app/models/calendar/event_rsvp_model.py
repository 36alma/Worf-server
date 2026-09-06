import datetime
from typing import Optional
import uuid
import uuid6
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from db.base import Base


class EventRsvp(Base):
    __tablename__ = "event_rsvp"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7,)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "group_calendar_event.id", ondelete="CASCADE"), nullable=False, index=True,)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="CASCADE"), nullable=False, index=True,)

    status: Mapped[str] = mapped_column(String(10), nullable=False)

    responded_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None)

    __table_args__ = (
        CheckConstraint("status IN ('GOING','NOT_GOING','MAYBE')", name="ck_event_rsvp_status"),
        UniqueConstraint("event_id", "user_id", name="uq_event_rsvp_event_user"),
    )
