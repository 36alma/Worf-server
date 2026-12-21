from schemas.IN.bearer import Bearer
class GetAllRole(Bearer):
    pass

class EditRole(Bearer):
    role_id:str
    unlink:tuple[str]
    link:tuple[str]
