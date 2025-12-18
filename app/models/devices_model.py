import datetime 
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, TIMESTAMP, String, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid
from core import config
if TYPE_CHECKING:
    from models.user_model import User
class Devices(Base):
    __tablename__ ="devices"

    id:Mapped[str] = mapped_column(UUID(as_uuid=True),primary_key=True,nullable=False,unique=True,default=uuid.uuid4)
    name:Mapped[str] = mapped_column(String(255),nullable=False)
    type:Mapped[str] = mapped_column(String(255),nullable=False)
    safe_device:Mapped[bool] = mapped_column(Boolean,nullable=False,default=False)
    ip_address: Mapped[str] = mapped_column(String(255),nullable=False)
    status:Mapped[list[str]] = mapped_column(JSON(),nullable=False)
    last_authentication:Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True),ForeignKey("users.id",ondelete="CASCADE"))
    created_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())

    user:Mapped["User"] = relationship("User",back_populates="devices")
