from typing import TYPE_CHECKING
from sqlalchemy import ForeignKey, Integer, UUID, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
from db.base import Base
import datetime 
from core.config import config
from models.permission_model import Permission

if TYPE_CHECKING:
    from models.role_model import Role


class RolePermission(Base):
    __tablename__ = 'role_permissions'

    id: Mapped[str] = mapped_column(UUID(True), primary_key=True, index=True, default=uuid6.uuid7())
    role_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('roles.id', ondelete="CASCADE"), nullable=False)
    permission_id: Mapped[int] = mapped_column(Integer, ForeignKey('permissions.id', ondelete="CASCADE"), nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    modified_at: Mapped[float | None] = mapped_column(TIMESTAMP, nullable=True, default=None)

    role: Mapped["Role"] = relationship("Role", back_populates="role_permissions")
    permission: Mapped["Permission"] = relationship("Permission", back_populates="role_permissions")
