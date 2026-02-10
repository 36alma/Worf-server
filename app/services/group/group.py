from uuid import UUID
from core import logger,MissingPrerequisites

from schemas.IN import CreateGroup as CrateGroup_Input
from schemas.IN import DeleteGroup as DeleteGroup_Input
from schemas.IN import GetUserGroup as GetUserGroup_Input
from schemas.IN import GetGroup as GetGroup_Input
from schemas.IN import ModifyGroupBase as ModifyGroupBase_Input
from schemas.IN import CreateAddUserToGroup as CreateAddUserToGroup_Input

from schemas.JSON.group import GroupSchemas

from services.group.utils.create import CreateGroup
from services.group.utils.get import GroupID
from services.group.utils.delete import DeleteGroup
from utils.getuserid import GetUserId

from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID
from services.group.utils.get.member.group_member_len_from_group_id import GetGroupMemberLenFromGroupID
from services.group.utils.get.group_name import GetGroupName
from services.group.utils.get.group_description import GetGroupDescription
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.modify.group import ModifyGroup
from services.group.utils.create.member import CreateGroupMember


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
        bearer = group.Bearer
        if isinstance(bearer,str):
            bearer = bearer.strip()
        if isinstance(bearer,str) and bearer:
            user_id = GetUserId(ip=ip,access_token=bearer)()
            if user_id is not None:
                encrypted_groups:list[dict[str,str|int|None]] = []
                raw_group_ids = GetGroupMemberAllGroupFromUserID(ip=ip,user_id=user_id)
                for group_id in raw_group_ids:
                    id = GroupID().encode(group_id)
                    name = GetGroupName(ip=ip,group_id=group_id)
                    description = GetGroupDescription(ip=ip,group_id=group_id)
                    member_number = GetGroupMemberLenFromGroupID(ip=ip,group_id=group_id)
                    if name:
                        encrypted_groups.append(GroupSchemas(id=id,name=name,description=description,member_number=member_number).to_dict())
                return encrypted_groups
    
    def getallgroup(self,ip:str):
        return GetAllGroup(ip)
    
    def deletegroup(self,ip:str,group:DeleteGroup_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        result = DeleteGroup(ip=ip,group_id=group_id)
        if result == True:
            return {"message": f"Csoport sikeresen törölve: group_id:{en_group_id}"}

    def modifygroupbase(self,ip:str,group:ModifyGroupBase_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        result = ModifyGroup(ip=ip,group_id=group_id,group_name=group.group_name,group_description=group.group_description)
        return {"modified":result}

    def createaddusertogroup(self,ip:str,group:CreateAddUserToGroup_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        user_id 
        resutl = CreateGroupMember(ip=ip,group_id=group_id,user_id=user_id)