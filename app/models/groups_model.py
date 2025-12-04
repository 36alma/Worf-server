from sqlalchemy import TIMESTAMP, UUID, String
from sqlalchemy.orm import Mapped,  mapped_column
import uuid6
from db.base import Base
import datetime
from core import config
class Groups(Base):
    __tablename__ = "groups"

    id: Mapped[str] = mapped_column(UUID(True),default=uuid6.uuid7(),primary_key=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False)
    created_at:Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp(),nullable=False)
    modified_at:Mapped[float] = mapped_column(TIMESTAMP,nullable=True,default=None)