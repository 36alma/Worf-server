import datetime
from sqlalchemy import DateTime, UUID, ForeignKey, String, TEXT, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base
from typing import Any
from sqlalchemy import Enum as SqlEnum
from enum import Enum
import uuid


class Status_Type(Enum):
    Send = "SEND"
    Delivered = "DELIVERED"
    Failed = "FAILED"
    Device_not_registered = "DEVICE_NOT_REGISTERED"


class NotificationLogs(Base):
    __tablename__ = "notification_logs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True)
    push_id: Mapped[uuid.UUID] = mapped_column(UUID(True), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(True), ForeignKey("users.id"), nullable=False)
    token: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(TEXT, nullable=True)
    data: Mapped[dict[Any, Any]] = mapped_column(JSONB, nullable=True)
    status: Mapped[Status_Type] = mapped_column(SqlEnum(Status_Type, name="status_type"))
    sent_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
