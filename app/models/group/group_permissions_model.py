import datetime
from sqlalchemy import UUID, String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import uuid
from db.base import Base
from typing import TYPE_CHECKING, Optional, List

if TYPE_CHECKING:
    from models.group.group_role_permission_model import GroupRolePermission
    from models.group.group_roles_model import GroupRoles


class GroupPermissions(Base):
    """
    Globális csoport-jogosultság sablonokat leíró modell.

    A tábla nem csoporthoz kötött, ezért szándékosan nincs benne `group_id`.
    Egy rekord egy újrafelhasználható jogosultság-definíciót reprezentál
    (pl. `group.members.read`, `group.members.write`), amit több különböző
    csoport szerepköre is használhat.

    Kapcsolatok:
    - `group_roles`: many-to-many kapcsolat a `group_roles` táblával a
      `group_role_permission` bridge táblán keresztül.
    - `group_role_permissions`: közvetlen association-lista a bridge rekordokhoz.

    Megjegyzés:
    A tényleges "melyik role kapta meg ezt a jogosultságot" hozzárendelést
    a `GroupRolePermission` táblában kezeljük.
    """
    __tablename__ = "group_permissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid6.uuid7, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    group_roles: Mapped[List["GroupRoles"]] = relationship(
        "GroupRoles",
        secondary="group_role_permission",
        back_populates="group_permissions",
        passive_deletes=True,
        overlaps="group_role_permissions,group_permission",
    )
    group_role_permissions: Mapped[List["GroupRolePermission"]] = relationship(
        "GroupRolePermission",
        back_populates="group_permission",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="group_roles,group_permissions,group_role",
    )
