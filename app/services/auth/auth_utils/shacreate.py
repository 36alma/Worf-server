import hashlib
from typing import Optional
from uuid6 import uuid7
class SHACreate():
    def __new__(cls,text:Optional[str]) -> str:
        if text != None:
            return hashlib.sha256(text.encode('utf-8')).hexdigest()
        else:
            return hashlib.sha256(str(uuid7()).encode('utf-8')).hexdigest()