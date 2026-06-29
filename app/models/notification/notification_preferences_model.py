from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, BOOLEAN, DateTime, ForeignKey, String, Enum, func
from datetime import datetime
import uuid
import uuid6
from .notification_type_enum import Notification_Type_ENUM


class NotificationPreferences(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), default=uuid6.uuid7, primary_key=True, nullable=False, unique=False)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("groups.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)
    channel: Mapped[Notification_Type_ENUM] = mapped_column(
        Enum(Notification_Type_ENUM), nullable=False)
    enabled: Mapped[bool] = mapped_column(BOOLEAN, nullable=False, default=True)
    force: Mapped[bool] = mapped_column(BOOLEAN, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=func.now())
