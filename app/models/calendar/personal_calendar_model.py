from db.base import Base
from sqlalchemy import UUID, ForeignKey, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid
import datetime
from typing import TYPE_CHECKING, Optional
if TYPE_CHECKING:
    from models.user.user_model import User


class PersonalCalendar(Base):
    __tablename__ = "personal_calendar"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True, unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    user: Mapped["User"] = relationship("User", back_populates="personal_calendar")
