from uuid import UUID
from core import logger
from schemas.IN import CreateGroup as CrateGroup_Input
from services.group.utils.create import CreateGroup
class Group():
    def __init__(self) -> None:
        logger.info(False,e="Group service Initing")
    
    def creategroup(self,ip:str,group:CrateGroup_Input):
        name = group.name
        description = group.description
        result = CreateGroup(ip=ip,name=name,description=description)
        if isinstance(result,UUID):
            return {"message": "Csoport létrehozva."}
