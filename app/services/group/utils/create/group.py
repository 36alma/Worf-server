from sqlalchemy.exc import IntegrityError,DBAPIError
from models import groups_model
from db.session import SessionLocal
from core import DatabaseError
from uuid import UUID
class CreateGroup():
    def __new__(cls,ip:str,name:str,description:None|str = None) -> UUID|None:
        with SessionLocal() as Session:
            with Session.begin():
                new_group = groups_model.Groups(name=name,description=description)
                Session.add(new_group)
                try:
                    Session.commit()
                    group_id = new_group.id
                except IntegrityError:
                    Session.rollback()
                    raise DatabaseError(ip=ip,message="Failed to create group due to integrity constraint.")
                except DBAPIError as exc:
                    Session.rollback()
                    error_detail = getattr(exc, "orig", exc)
                    raise DatabaseError(ip=ip,message=f"Database error while creating group: {error_detail}")
        return group_id