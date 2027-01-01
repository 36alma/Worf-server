from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import DateTime, UUID, Boolean, ForeignKey, String, func
import uuid6
import uuid
import datetime
from typing import Optional


class PushTokens(Base):
    __tablename__ = "push_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    device_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    device_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # Melyik bejelentkezési eszközről regisztrálták: a kiléptetés ezt deaktiválja.
    device_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), default=func.now())
    update_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), default=func.now())
    last_used_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=True, default=None)
