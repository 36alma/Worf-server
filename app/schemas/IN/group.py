from typing import Optional
from schemas.IN.bearer import Bearer

class CreateGroup(Bearer):
    name:str
    description:Optional[str] = None