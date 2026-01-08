from uuid6 import uuid7
from typing import List, TYPE_CHECKING
from sqlalchemy import ForeignKey, UUID, String,TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import datetime 
from core.config import config

if TYPE_CHECKING:
    from models.role_permission_model import RolePermission


class Permission(Base):
    __tablename__ = 'permissions'

    id: Mapped[str] = mapped_column(UUID(True), primary_key=True, index=True, autoincrement=True, default=uuid7())
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False) # read.calendar stb
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tag:Mapped[str|None] = mapped_column(String(255),ForeignKey("permission_tags.id"),nullable=True)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    modified_at: Mapped[float | None] = mapped_column(TIMESTAMP, nullable=True, default=None)

    role_permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
