import datetime
from uuid6 import uuid7
from typing import List, TYPE_CHECKING, Optional
from sqlalchemy import ForeignKey, UUID, String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.permissions.role_permission_model import RolePermission


class Permission(Base):
    __tablename__ = 'permissions'

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True, index=True, default=uuid7())
    name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False)  # read.calendar stb
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tag: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(True), ForeignKey("permission_tags.id"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    role_permissions: Mapped[List["RolePermission"]] = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
