from typing import List, TYPE_CHECKING
from sqlalchemy import String, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid
import datetime as dt
from core.config import config

if TYPE_CHECKING:
    from models.user_model import User
    from models.role_permission_model import RolePermission

class Role(Base):
    __tablename__ = 'roles'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[dt.datetime] = mapped_column(TIMESTAMP, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at: Mapped[dt.datetime | None] = mapped_column(TIMESTAMP, nullable=True, default=None)

    users: Mapped[List["User"]] = relationship("User", back_populates="role", passive_deletes=True)
    role_permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
