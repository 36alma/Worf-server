from typing import Optional
from schemas.IN.bearer import Bearer
class CreateGroup(Bearer):
    name:str
    description:Optional[str] = None

class DeleteGroup(Bearer):
    group_id:str

class GetUserGroup(Bearer):
    pass

class GetGroups(Bearer):
    pass

class GetGroup(Bearer):
    group_id: str

class ModifyGroupBase(Bearer):
    group_id:str
    group_name:Optional[str] = None
    group_description:Optional[str] = None


class CreateAddUserToGroup(Bearer):
    group_id:str
    user_id:str

class DeleteRemoveUserFromGroup(Bearer):
    group_id:str
    user_id:str
