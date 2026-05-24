from schemas.IN.bearer import Bearer
from typing import Optional

class UploadStart(Bearer):
    group_id:Optional[str]
    filename:str
    total_parts:int

class UploadComplete(UploadStart):
    upload_id:str
