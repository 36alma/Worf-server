from models import groups_model
from uuid import UUID
from db.session import SessionLocal
from core import GroupNotFound


class GetGroupName():
    """
    Fetch a group's name by ID.

    Parameters:
        ip (str | bool): Request origin used for error context.
        group_id (UUID): Identifier of the group to look up.

    Returns:
        str: The group's name when found.

    Raises:
        GroupNotFound: If no group exists with the given ID.
    """
    def __new__(cls, ip: str | bool, group_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            db_group = Session.query(
                groups_model.Groups).filter(
                groups_model.Groups.id == group_id).first()
            if db_group:
                return db_group.name
            else:
                raise GroupNotFound(
                    message=f"(GROUP_ID:{group_id}) A megadott csoport nem található.", ip=ip)
