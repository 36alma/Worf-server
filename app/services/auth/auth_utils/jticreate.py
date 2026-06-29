from uuid6 import uuid7
import hashlib


class JTICreate():
    """JTI (JWT Token Identifier) létrehozására szolgáló helper objektum.

    Példa:
        jti = JTICreate()
        print(jti)

    Paraméterek:
        None
    Visszatérési érték:
        A generált JTI.
    Kivételek:
        None
    """
    def __new__(cls):  # type: ignore[misc]
        access_token_uuid: bytes = uuid7().bytes
        access_token_hash = hashlib.sha256(access_token_uuid).hexdigest()
        return str(access_token_hash)
