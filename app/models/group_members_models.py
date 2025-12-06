from db.base import Base
from sqlalchemy import UUID, ForeignKey, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import datetime
from core import config
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.groups_model import Groups
    from models.user_model import User

class GroupMembers(Base):
    __tablename__ = "group_members"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp(),nullable=False)
    modified_at: Mapped[float | None] = mapped_column(TIMESTAMP, nullable=True, default=None)
    
    group: Mapped["Groups"] = relationship("Groups", back_populates="group_members")
    user: Mapped["User"] = relationship("User", back_populates="group_members")
