import uuid
from sqlalchemy import UUID, Boolean, ForeignKey, String,DateTime
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base
from typing import TYPE_CHECKING, Optional
import datetime
if TYPE_CHECKING:
    from models.group_calendar_model import GroupCalendar

class GroupCalendarEvent(Base):
    __tablename__ = "group_calendar_event"

    id: Mapped[uuid.UUID] = mapped_column(UUID,primary_key=True,default=uuid6.uuid7())
    calendar_id:Mapped[uuid.UUID] = mapped_column(UUID,ForeignKey("group_calendar.id",ondelete="CASCADE"),nullable=False)
    name:Mapped[str] = mapped_column(String,nullable=False)
    location:Mapped[Optional[str]] = mapped_column(String,nullable=True,default=None)
    all_day:Mapped[bool] = mapped_column(Boolean,nullable=False,default=False)
    starts_at:Mapped[Optional[datetime.datetime]] = mapped_column(DateTime,nullable=True,default=None)
    end_at:Mapped[Optional[datetime.datetime]] = mapped_column(DateTime,nullable=True,default=None)