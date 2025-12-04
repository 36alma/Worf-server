from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import TIMESTAMP, UUID, String
import uuid6
import datetime
from core import config
class PermissionTagModel(Base):
    __tablename__ = "permission_tags"

    id: Mapped[str] = mapped_column(UUID(True),primary_key=True,default=uuid6.uuid7)
    name:Mapped[str] = mapped_column(String(255),nullable=False,unique=True) 
    description:Mapped[str] = mapped_column(String(255),nullable=True, default=None)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ))
    modified_at:Mapped[float] = mapped_column(TIMESTAMP,nullable=True, default=None)