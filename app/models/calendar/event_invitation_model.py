import datetime
from typing import Optional
import uuid
import uuid6
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from db.base import Base


class EventInvitation(Base):
    __tablename__ = "event_invitation"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7,)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "group_calendar_event.id", ondelete="CASCADE"), nullable=False, index=True,)
    invited_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="CASCADE"), nullable=False, index=True,)
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="CASCADE"), nullable=False,)

    status: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING")

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now())
    responded_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None)

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','ACCEPTED','DECLINED')", name="ck_event_invitation_status"),
        UniqueConstraint("event_id", "invited_user_id", name="uq_event_invitation_event_invited_user"),
    )
