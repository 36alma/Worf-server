import datetime
from sqlalchemy import TIMESTAMP, UUID, ForeignKey, String,TEXT
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base
from typing import Any
from sqlalchemy import Enum as SqlEnum
from enum import Enum
from core import config
class Status_Type(Enum):
    Send = "SEND"
    Delivered = "DELIVERED"
    Failed = "FAILED"
    Device_not_registered = "DEVICE_NOT_REGISTERED"

class NotificationLogs(Base):
    __tablename__ = "notification_logs"
    id:Mapped[str] = mapped_column(UUID(True),primary_key=True)
    user_id:Mapped[str] = mapped_column(UUID(True),ForeignKey("users.id"),nullable=False)
    token:Mapped[str] = mapped_column(String(255),nullable=False)
    title:Mapped[str] = mapped_column(String(255),nullable=False)
    body:Mapped[str] = mapped_column(TEXT,nullable=True)
    data:Mapped[dict[Any,Any]] = mapped_column(JSONB,nullable=True)
    status:Mapped[Status_Type] = mapped_column(SqlEnum(Status_Type,name="status_type"))
    expo_ticket_id: Mapped[str] = mapped_column(String(255),nullable=True)
    error_message: Mapped[str] = mapped_column(TEXT,nullable=True)
    sent_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    