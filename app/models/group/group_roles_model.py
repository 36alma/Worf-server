from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, ForeignKey, String, DateTime, func
import uuid6
import uuid
import datetime
from typing import List, TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from models.group.group_role_permission_model import GroupRolePermission
    from models.group.group_permissions_model import GroupPermissions
    from models.group.groups_model import Groups


class GroupRoles(Base):
    """
    Csoporton belüli szerepköröket tároló modell.

    Egy szerepkör mindig egy konkrét csoporthoz tartozik (`group_id`), és
    a jogosultságai nem közvetlen oszlopokban vannak tárolva, hanem a
    `group_role_permission` kapcsolótáblán keresztül.

    Kapcsolatok:
    - `group`: a tulajdonos `Groups` rekord.
    - `group_permissions`: many-to-many lista a globális jogosultságokhoz
      (`GroupRolePermissions`) a bridge táblán keresztül.
    - `group_role_permissions`: közvetlen association-lista a bridge rekordokhoz.
    """
    __tablename__ = "group_roles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    group: Mapped["Groups"] = relationship("Groups", back_populates="group_roles")
    group_permissions: Mapped[List["GroupPermissions"]] = relationship(
        "GroupPermissions",
        secondary="group_role_permission",
        back_populates="group_roles",
        passive_deletes=True,
        overlaps="group_role_permissions,group_permission",
    )
    group_role_permissions: Mapped[List["GroupRolePermission"]] = relationship(
        "GroupRolePermission",
        back_populates="group_role",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="group_permissions,group_roles,group_permission",
    )
