import datetime
from core import config
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import TIMESTAMP, UUID, Boolean, ForeignKey, String
import uuid6
class Push_tokens(Base):
    __tablename__ = "push_tokens"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",ondelete="CASCADE"),nullable=False)
    token:Mapped[str] = mapped_column(String(255),nullable=False,unique=True)
    device_type:Mapped[str|None] = mapped_column(String(20),nullable=True)
    device_name: Mapped[str|None] = mapped_column(String(100),nullable=True)
    is_active:Mapped[bool] = mapped_column(Boolean, default=True,nullable=False)
    created_at:Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    update_at:Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    last_used_at:Mapped[float] = mapped_column(TIMESTAMP,nullable=True,default=None)
    