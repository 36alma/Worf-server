from sqlalchemy import TIMESTAMP, UUID, String
from sqlalchemy.orm import Mapped,  mapped_column, relationship
import uuid6
from db.base import Base
import datetime
from core import config
from typing import List, TYPE_CHECKING
if TYPE_CHECKING:
    from models.group_roles_model import GroupRoles
    from models.group_members_models import GroupMembers

class Groups(Base):
    __tablename__ = "groups"

    id: Mapped[str] = mapped_column(UUID(True),default=uuid6.uuid7(),primary_key=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False)
    created_at:Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp(),nullable=False)
    modified_at:Mapped[float] = mapped_column(TIMESTAMP,nullable=True,default=None)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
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