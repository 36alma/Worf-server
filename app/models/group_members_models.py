from db.base import Base
from sqlalchemy import UUID, ForeignKey, DateTime,func,UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import uuid
import datetime
from typing import TYPE_CHECKING,Optional
if TYPE_CHECKING:
    from models.groups_model import Groups
    from models.user_model import User

class GroupMembers(Base):
    __tablename__ = "group_members"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True),default=func.now(),nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True, default=None)
    
    group: Mapped["Groups"] = relationship("Groups", back_populates="group_members")
    user: Mapped["User"] = relationship("User", back_populates="group_members")
    __table_args__ = (
        UniqueConstraint(
            'group_id','user_id',name="unique_group_user_id"
        )
    )