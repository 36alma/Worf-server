import datetime
from typing import Optional
import uuid
import uuid6
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from db.base import Base


class EventAttendance(Base):
    __tablename__ = "event_attendance"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7,)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "group_calendar_event.id", ondelete="CASCADE"), nullable=False, index=True,)
    # Akiről a rekord szol (a jelenlet targya)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="CASCADE"), nullable=False, index=True,)

    attended: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL")
    # Aki jelolte (a jelenlet-igazolo, magasabb jogosultsagu felhasznalo)
    marked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False,)
    note: Mapped[Optional[str]] = mapped_column(String, nullable=True, default=None)

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None)

    __table_args__ = (
        CheckConstraint("source IN ('MANUAL')", name="ck_event_attendance_source"),
        UniqueConstraint("event_id", "user_id", name="uq_event_attendance_event_user"),
    )
