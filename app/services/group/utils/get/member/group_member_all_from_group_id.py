from db.session import SessionLocal
from models import group_members_models
from core import RecordNotFoundError,DatabaseError
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
class GetGroupMemberAllFromGroupID():
    def __new__(cls,ip:str,group_id:UUID):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    users_id:list[UUID]= []
                    db_group_members = Session.query(group_members_models.GroupMembers).filter(group_members_models.GroupMembers.group_id == group_id)
                    if db_group_members:
                        for i in db_group_members:
                            users_id.append(i.user_id)
                    else:
                        raise RecordNotFoundError(ip=ip,message=f"A megadott {group_id} azonosítóval nem találhatóak csoporttagok.")
            except SQLAlchemyError:
                raise DatabaseError(ip=ip,message=f"Adatbázis-hiba történt a csoporttagok lekérdezése közben (group_id: {group_id}).")
