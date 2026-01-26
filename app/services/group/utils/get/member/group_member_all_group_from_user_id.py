from db.session import SessionLocal
from models import group_members_models
from core import RecordNotFoundError,DatabaseError
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
class GetGroupMemberAllGroupFromUserID():
    def __new__(cls,ip:str,user_id:UUID):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    users_id:list[UUID]= []
                    db_group_members = Session.query(group_members_models.GroupMembers).filter(group_members_models.GroupMembers.user_id == user_id)
                    if db_group_members:
                        for i in db_group_members:
                            users_id.append(i.group_id)
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"Nem található csoporttagság a megadott felhasználóhoz. Ellenőrizd, hogy a user_id helyes-e. (USER_ID: {user_id})"
                        )
            except SQLAlchemyError:
                raise DatabaseError(
                    ip=ip,
                    message=f"A csoporttagságok lekérdezése közben váratlan adatbázishiba történt. Próbáld újra később, vagy jelezd az üzemeltetésnek. (USER_ID: {user_id})"
                )
