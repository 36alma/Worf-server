import datetime
from typing import Optional
import uuid
import uuid6
from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from db.base import Base


class EventAttendanceAudit(Base):
    """Append-only naplo: sose modosul, csak uj sor kerul bele minden jelenlet-valtozaskor."""

    __tablename__ = "event_attendance_audit"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7,)
    event_attendance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "event_attendance.id", ondelete="CASCADE"), nullable=False, index=True,)

    previous_attended: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=None)
    new_attended: Mapped[bool] = mapped_column(Boolean, nullable=False)

    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False,)
    changed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now())
    ip: Mapped[str] = mapped_column(String, nullable=False)
