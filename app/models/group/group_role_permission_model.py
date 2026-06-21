from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, DateTime, func, ForeignKey, UniqueConstraint
import uuid6
import uuid
import datetime
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from models.group.group_permissions_model import GroupPermissions
    from models.group.group_roles_model import GroupRoles


class GroupRolePermission(Base):
    """
    Kapcsolótábla (association model) a csoportszerepek és globális jogosultságok között.

    Feladata:
    - összeköti a `GroupRoles` és `GroupRolePermissions` rekordokat,
    - biztosítja, hogy egy role-permission pár csak egyszer szerepelhessen
      (`uq_group_role_permission_pair` unique constraint),
    - kezeli a kétirányú ORM bejárhatóságot mindkét oldal felé.

    Adatintegritás:
    - `group_role_id` -> `group_roles.id` (CASCADE delete)
    - `group_permission_id` -> `group_permissions.id` (CASCADE delete)
    """
    __tablename__ = "group_role_permission"
    __table_args__ = (
        UniqueConstraint(
            "group_role_id",
            "group_permission_id",
            name="uq_group_role_permission_pair"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), primary_key=True, nullable=False, unique=True, default=uuid6.uuid7)
    group_role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("group_roles.id", ondelete="CASCADE"), nullable=False
    )
    group_permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("group_permissions.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    group_role: Mapped["GroupRoles"] = relationship(
        "GroupRoles",
        back_populates="group_role_permissions",
        overlaps="group_permissions,group_roles",
    )
    group_permission: Mapped["GroupPermissions"] = relationship(
        "GroupPermissions", back_populates="group_role_permissions"
    )
