import datetime
from typing import List, TYPE_CHECKING, Optional
from sqlalchemy import String, DateTime, UUID, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid6
import uuid

if TYPE_CHECKING:
    from models.user.user_model import User
    from models.permissions.role_permission_model import RolePermission


class Role(Base):
    __tablename__ = 'roles'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, index=True, default=uuid6.uuid7)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    users: Mapped[List["User"]] = relationship("User", back_populates="role", passive_deletes=True)
    role_permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
