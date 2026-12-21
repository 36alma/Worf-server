from collections.abc import Iterable
from uuid import UUID

from sqlalchemy.orm import Session as OrmSession

from models import group_members_models, group_roles_model


def GetGroupRoleNames(Session: OrmSession, group_id: UUID, user_ids: Iterable[UUID]) -> dict[UUID, str]:
    """A megadott felhasználók csoportbeli szerepkörének neve (`GroupMembers` → `GroupRoles`).

    Akinek nincs szerepköre, vagy nem tagja a csoportnak, az kimarad a válaszból.
    A hívó tranzakciójában fut - a résztvevő felvételekor ebből készül a snapshot.
    """
    unique_user_ids = set(user_ids)
    if not unique_user_ids:
        return {}
    rows = (
        Session.query(group_members_models.GroupMembers.user_id, group_roles_model.GroupRoles.name)
        .join(
            group_roles_model.GroupRoles,
            group_roles_model.GroupRoles.id == group_members_models.GroupMembers.group_role_id,
        )
        .filter(
            group_members_models.GroupMembers.group_id == group_id,
            group_members_models.GroupMembers.user_id.in_(unique_user_ids),
        )
        .all()
    )
    return {user_id: role_name for user_id, role_name in rows}
