from db.session import SessionLocal
from uuid import UUID
from models import group_members_models
from core import DatabaseError, DatabaseRecordError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
class CreateGroupMember():
    def __new__(cls,ip:str,group_id:UUID,user_id:UUID) -> UUID|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_members = group_members_models.GroupMembers(
                        group_id=group_id,
                        user_id=user_id
                    )
                    Session.add(new_group_members)
                    return new_group_members.id
            except IntegrityError:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A felhasználó már tagja ennek a csoportnak. Nem hozható létre duplikált csoporttag."
                )
            except SQLAlchemyError:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a csoporttag mentése közben. Próbáld meg később újra."
                )
