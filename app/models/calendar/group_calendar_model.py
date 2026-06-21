from db.base import Base
from sqlalchemy import UUID, ForeignKey, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid
import uuid6
import datetime
from typing import TYPE_CHECKING, Optional
if TYPE_CHECKING:
    from models.group.groups_model import Groups


class GroupCalendar(Base):
    __tablename__ = "group_calendar"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), primary_key=True, unique=True, nullable=False, default=uuid6.uuid7())
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("groups.id", ondelete="CASCADE"), nullable=False)
    calendar_name: Mapped[str] = mapped_column(String, nullable=False)
    calendar_description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    groups: Mapped["Groups"] = relationship("Groups", back_populates="group_calendar")
