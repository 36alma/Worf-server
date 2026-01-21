from models import groups_model
from uuid import UUID
from db.session import SessionLocal
from core import GroupNotFound
class GetGroupName():
    def __new__(cls,ip:str|bool,group_id:UUID):
        with SessionLocal() as Session:
            db_group = Session.query(groups_model.Groups).filter(groups_model.Groups.id == group_id).first()
            if db_group:
                return db_group.name
            else:
                raise GroupNotFound(message=f"(GROUP_ID:{group_id}) A megadott csoport nem található.",ip=ip)
