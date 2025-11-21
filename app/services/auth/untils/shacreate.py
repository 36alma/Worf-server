import hashlib
from uuid6 import uuid7
class SHACreate():
    def __new__(cls) -> str:
        return hashlib.sha256(str(uuid7()).encode('utf-8')).hexdigest()