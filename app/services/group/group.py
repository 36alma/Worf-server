from uuid import UUID
from core import logger
from schemas.IN import CreateGroup as CrateGroup_Input
from schemas.IN import DeleteGroup as DeleteGroup_Input
from schemas.IN import GetUserGroup as GetUserGroup_Input
from services.group.utils.create import CreateGroup
from services.group.utils.get import GroupID
from services.group.utils.delete import DeleteGroup
from utils.getuserid import GetUserId
from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID
class Group():
    def __init__(self) -> None:
        logger.info(False,e="Group service Initing")
    
    def creategroup(self,ip:str,group:CrateGroup_Input):
        name = group.name
        description = group.description
        result = CreateGroup(ip=ip,name=name,description=description)
        if isinstance(result,UUID):
            return {"message": "Csoport létrehozva."}

    def getusergroups(self,ip:str,group:GetUserGroup_Input):
        bearer = GetUserGroup_Input.Bearer
        if isinstance(bearer,str):
            user_id = GetUserId(ip=ip,access_token=bearer)()
            if user_id is not None:
                encrypted_group_ids:list[str] = []
                raw_group_ids = GetGroupMemberAllGroupFromUserID(ip=ip,user_id=user_id)
                for group_id in raw_group_ids:
                    encrypted_group_ids.append(GroupID().encode(group_id=group_id))
                return encrypted_group_ids
    def deletegrop(self,ip:str,group:DeleteGroup_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        DeleteGroup(ip=ip,group_id=group_id)