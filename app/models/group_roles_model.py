from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, ForeignKey, String, DateTime,func
import uuid6
import uuid
from typing import List, TYPE_CHECKING
if TYPE_CHECKING:
    from models.group_permissions_model import GroupRolePermissions
    from models.groups_model import Groups
class GroupRoles(Base):
    __tablename__ = "group_roles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[float] = mapped_column(DateTime(True),default=func.now(),nullable=False)
    modified_at: Mapped[float | None] = mapped_column(DateTime(True), nullable=True, default=None)

    group: Mapped["Groups"] = relationship("Groups", back_populates="group_roles")
    group_permissions: Mapped[List["GroupRolePermissions"]] = relationship(
        "GroupRolePermissions",
        back_populates="group_role",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
