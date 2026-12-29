from datetime import datetime,timedelta
from typing import Optional, TYPE_CHECKING
import uuid
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, Boolean, DateTime, String, ForeignKey, func
if TYPE_CHECKING:
    from models.user.user_model import User
from uuid6 import uuid7
from core import config
class TelegramLinkToken(Base):
    __tablename__ = "telegramlinktoken"

    id:Mapped[uuid.UUID] = mapped_column(UUID(True),primary_key=True,default=uuid7,nullable=False)
    token:Mapped[str] = mapped_column(String(255),nullable=False,unique=True,index=True)
    user_id:Mapped[uuid.UUID] = mapped_column(UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    user:Mapped["User"] = relationship("User", back_populates="telegram_tokens", lazy="selectin")
    used:Mapped[bool] = mapped_column(Boolean,nullable=False,default=False)
    created_at:Mapped[datetime] = mapped_column(DateTime(True),nullable=False,server_default=func.now())
    expired_at:Mapped[datetime] = mapped_column(DateTime(True),nullable=False,default=lambda: datetime.now(config.Timezone_OBJ) + timedelta(minutes=10))
    used_at:Mapped[Optional[datetime]] = mapped_column(DateTime(True),nullable=True,default=None)
