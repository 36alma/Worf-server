from sqlalchemy import DateTime, UUID, String,func
from sqlalchemy.orm import Mapped,  mapped_column, relationship, relationships
import uuid6
import uuid
import datetime
from db.base import Base
from typing import List, TYPE_CHECKING, Optional
if TYPE_CHECKING:
    from models.group.group_roles_model import GroupRoles
    from models.group.group_members_models import GroupMembers
    from models.calendar.group_calendar_model import GroupCalendar
    from models.post.post_model import Post
    from models.files.files import Files
class Groups(Base):
    __tablename__ = "groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True),default=uuid6.uuid7,primary_key=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False)
    created_at:Mapped[datetime.datetime] = mapped_column(DateTime(True),default=func.now(),nullable=False)
    modified_at:Mapped[datetime.datetime] = mapped_column(DateTime(True),nullable=True,default=None)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    group_roles: Mapped[List["GroupRoles"]] = relationship(
        "GroupRoles",
        back_populates="group",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    group_members: Mapped[List["GroupMembers"]] = relationship(
        "GroupMembers",
        back_populates="group",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    group_calendar: Mapped[List["GroupCalendar"]] = relationship(
        "GroupCalendar",
        back_populates="groups",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    posts: Mapped[List["Post"]] = relationship(
        "Post",
        back_populates="group",
        passive_deletes=True,
    )
    files: Mapped[list["Files"]] = relationship(
        "Files",
        back_populates="group",
        passive_deletes=True,
    )
