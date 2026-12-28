from uuid import UUID

from sqlalchemy import select, update

from db.session import SessionLocal
from models import group_members_models, group_roles_model

GroupMembers = group_members_models.GroupMembers
GroupRoles = group_roles_model.GroupRoles


def AssignGroupRoleByName(group_id: UUID, user_id: UUID, role_name: str) -> None:
    """A tag megkapja a csoport megadott nevű szerepkörét. Ha nincs ilyen szerepkör, szerepkör nélkül marad."""
    role_id = select(GroupRoles.id).where(GroupRoles.group_id == group_id, GroupRoles.name == role_name)
    with SessionLocal() as Session:
        with Session.begin():
            Session.execute(update(GroupMembers).where(
                GroupMembers.group_id == group_id, GroupMembers.user_id == user_id,
            ).values(group_role_id=role_id.scalar_subquery()))
