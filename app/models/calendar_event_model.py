import uuid
from sqlalchemy import UUID, Enum
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base
import enum
class CalendarType(str,enum.Enum):
    GROUP = "group"
    PERSONAL = "personal"
class CalendarEvent(Base):
    __tablename__ = "calendar_event"

    id: Mapped[uuid.UUID] = mapped_column(UUID,primary_key=True,default=uuid6.uuid7())
    calendar_type:Mapped[CalendarType] = mapped_column(Enum(CalendarType,name="calendar_type"),nullable=False)