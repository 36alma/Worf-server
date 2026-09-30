import datetime
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base
from .notification_channel_enum import NotificationChannel


class NotificationOptOut(Base):
    """Egy értesítési KIVÉTEL: alapból minden értesítés minden csatornán be van kapcsolva, és csak a letiltásokat
    tároljuk. Egy sor = a felhasználó nem kéri a `notification_type` típust a `channel` csatornán; a `group_id`
    NULL értéke minden csoportra, egy konkrét érték csak arra a csoportra vonatkozik."""
    __tablename__ = "notification_opt_outs"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "notification_type", "channel", "group_id",
            name="uq_notification_opt_outs_user_type_channel_group",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[NotificationChannel] = mapped_column(
        SqlEnum(NotificationChannel, name="notification_channel"), nullable=False)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
