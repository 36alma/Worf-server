from uuid import UUID
from db.session import SessionLocal
from models import group_roles_model
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from core import DatabaseRecordError, DatabaseError
class CreateGroupRole():
    def __new__(cls,ip:str,group_id:UUID,role_name:str,role_description:str|None = None) -> UUID:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_role = group_roles_model.GroupRoles(
                        group_id= group_id,
                        name= role_name,
                        description= role_description
                    )
                    Session.add(new_group_role)
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"Could not create role '{role_name}' for group {group_id}: "
                        f"integrity constraint violated. Details: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"Unexpected database error while creating role '{role_name}' "
                        f"for group {group_id}: {exc}"
                    ),
                )
        return new_group_role.id
