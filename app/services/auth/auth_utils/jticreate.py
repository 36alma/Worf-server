from uuid6 import uuid7
import hashlib
class JTICreate():
    def __new__(cls):
        access_token_uuid:bytes = uuid7().bytes
        access_token_hash = hashlib.sha256(access_token_uuid).hexdigest()
        return str(access_token_hash)