from core import logger
from schemas.IN import CreateGroup
class Group():
    def __init__(self) -> None:
        logger.info(False,e="Group service Initing")
    
    def creategroup(self,ip:str,group:CreateGroup):
        pass