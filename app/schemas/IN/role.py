from schemas.IN.bearer import Bearer
from pydantic import model_validator,ValidationInfo
from core import ValidationError
class GetAllRole(Bearer):
    pass

class EditRole(Bearer):
    role_id:str
    unlink:tuple[str]
    link:tuple[str]
