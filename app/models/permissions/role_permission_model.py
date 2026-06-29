from typing import TYPE_CHECKING, Optional
from sqlalchemy import ForeignKey, UUID, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import uuid
import datetime
from db.base import Base
from models.permissions.permission_model import Permission

if TYPE_CHECKING:
    from models.permissions.role_model import Role


class RolePermission(Base):
    __tablename__ = 'role_permissions'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), primary_key=True, index=True, default=uuid6.uuid7)
    role_id: Mapped[str] = mapped_column(
        UUID(
            as_uuid=True), ForeignKey(
            'roles.id', ondelete="CASCADE"), nullable=False)
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey('permissions.id', ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    role: Mapped["Role"] = relationship("Role", back_populates="role_permissions")
    permission: Mapped["Permission"] = relationship("Permission", back_populates="role_permissions")
