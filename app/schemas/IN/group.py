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