from typing import List, TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import datetime as dt
from app.core.config import config

if TYPE_CHECKING:
    from app.models.role_permission_model import RolePermission


class Permission(Base):
    __tablename__ = 'permissions'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True, default=None)

    role_permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
