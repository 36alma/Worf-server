from typing import Literal
from db.session import SessionLocal
from models import group_permissions_model
from core import DatabaseRecordError,DatabaseError
from uuid import UUID
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
class CreateGroupPermission():
    def __new__(cls,ip:str,group_permission_name:str,group_id:UUID,group_role_id:UUID,description:str|None= None) -> None|Literal[True]:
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
                    return True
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
