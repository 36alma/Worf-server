import hashlib
from typing import Optional
from uuid6 import uuid7


class SHACreate():
    """SHA256 hash létrehozására szolgáló helper objektum.
    Paraméterek:
        text: Optional[str]
            A hasholandó szöveg.
    Visszatérési érték:
        A hasholás eredménye.
    Kivételek:
        None
    """
    def __new__(cls, text: Optional[str] = None) -> str:  # type: ignore[misc]
        if text is not None:
            return hashlib.sha256(text.encode('utf-8')).hexdigest()
        else:
            return hashlib.sha256(str(uuid7()).encode('utf-8')).hexdigest()
