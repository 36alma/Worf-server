import datetime
from sqlalchemy import UUID, String, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import uuid
from db.base import Base
from typing import TYPE_CHECKING,Optional
if TYPE_CHECKING:
    from models.group_roles_model import GroupRoles
class GroupRolePermissions(Base):
    __tablename__ = "group_permissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID,default=uuid6.uuid7,primary_key=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    group_role_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('group_roles.id', ondelete="CASCADE"), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True),default=func.now(),nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True, default=None)

    group_role: Mapped["GroupRoles"] = relationship("GroupRoles", back_populates="group_permissions")
