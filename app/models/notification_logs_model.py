from db.base import Base
from sqlalchemy.orm import Mapped,mapped_column
from sqlalchemy import UUID,BOOLEAN,TIME, ForeignKey
from datetime import time
import uuid
class NotificationPreferences(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(True),ForeignKey("users.id",ondelete="CASCADE"),primary_key=True)
    enable_all: Mapped[bool] = mapped_column(BOOLEAN,nullable=False,default=True)
    enable_order_updates:Mapped[bool] = mapped_column(BOOLEAN,nullable=False,default=True)
    enable_chat_messages:Mapped[bool] = mapped_column(BOOLEAN,nullable=False,default=True)
    quiet_hours_start: Mapped[time] = mapped_column(TIME,nullable=True,default=None)
    quiet_hours_end: Mapped[time] = mapped_column(TIME,nullable=True,default=None)