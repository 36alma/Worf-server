from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, UUID, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import datetime as dt
from app.core.config import config

if TYPE_CHECKING:
    from app.models.role_model import Role
    from app.models.permission_model import Permission

class RolePermission(Base):
    __tablename__ = 'role_permissions'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    role_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('roles.id', ondelete="CASCADE"), nullable=False)
    permission_id: Mapped[int] = mapped_column(Integer, ForeignKey('permissions.id', ondelete="CASCADE"), nullable=False)
    created_by: Mapped[dt.datetime] = mapped_column(TIMESTAMP, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at: Mapped[dt.datetime | None] = mapped_column(TIMESTAMP, nullable=True, default=None)

    role: Mapped["Role"] = relationship("Role", back_populates="role_permissions")
    permission: Mapped["Permission"] = relationship("Permission", back_populates="role_permissions")
