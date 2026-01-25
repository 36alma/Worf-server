from db.session import SessionLocal
from models import group_permissions_model
from core import DatabaseRecordError,DatabaseError
from uuid import UUID
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
class CreateGroupPermission():
    """
    Lightweight factory that inserts a new group-role permission and returns its UUID.

    Behavior:
    - Opens a scoped SQLAlchemy session/transaction, creates `GroupRolePermissions`,
      commits, and returns the new record id.

    Returns:
    - `UUID`: primary key of the created permission when the insert succeeds.

    Raises:
    - `DatabaseRecordError`: integrity/uniqueness constraint violation (e.g. duplicate
      permission name for the same group/role).
    - `DatabaseError`: any other SQLAlchemy error raised during the transaction.

    Example:
    ```python
    from uuid import UUID
    from app.services.group.utils.create.permission import CreateGroupPermission

    new_id = CreateGroupPermission(
        ip="203.0.113.10",
        group_permission_name="can_invite",
        group_id=UUID("11111111-1111-1111-1111-111111111111"),
        group_role_id=UUID("22222222-2222-2222-2222-222222222222"),
        description="Allow inviting members",
    )
    ```
    """
    def __new__(cls,ip:str,group_permission_name:str,group_id:UUID,group_role_id:UUID,description:str|None= None) -> None|UUID:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_permission = group_permissions_model.GroupRolePermissions(
                        name = group_permission_name,
                        group_id = group_id,
                        group_role_id = group_role_id,
                        description = description
                    )
                    Session.add(new_group_permission)
                    return new_group_permission.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"Could not create permission '{group_permission_name}' "
                        f"for group {group_id} and role {group_role_id}: integrity constraint violated. "
                        f"Details: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"Unexpected database error while creating permission '{group_permission_name}' "
                        f"for group {group_id} and role {group_role_id}: {exc}"
                    ),
                )
