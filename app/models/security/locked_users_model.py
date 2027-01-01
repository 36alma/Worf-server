from sqlalchemy import String, DateTime, UUID, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid6
import uuid
import datetime
from typing import TYPE_CHECKING, Optional
if TYPE_CHECKING:
    from models.user.user_model import User


class LockedUsers(Base):
    __tablename__ = "locked_users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    expires_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    locked_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    lifted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="locked_users", foreign_keys=[user_id])
