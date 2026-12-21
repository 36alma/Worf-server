
from typing import Optional
from uuid import UUID
from pydantic import BaseModel
class Vote(BaseModel):
    voteid:UUID
    userid:Optional[str] = None
    name:Optional[str] = None
    isuserdeleted:bool = False


class PollOption(BaseModel):
    id:UUID
    text:str
    position:int
    votes:list[Vote]
