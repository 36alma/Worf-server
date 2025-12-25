from core import config
from argon2 import PasswordHasher
from typing import Any
from cryptography.fernet import Fernet
class DataEncryption():
    def __init__(self) -> None:
        self.raw_key = config.DATA_ENCRYPTION_KEY
        self.key = self.__hash_key()

    def encrypt(self,data:Any) -> Any:
        pass

    def decrypt(self,data:Any) -> Any:
        pass

    def __hash_key(self) -> str:
        """
        DO NOT CHANGE THIS FUNCTION. IF YOU DO, THE KEY WILL NOT BE HASHED CORRECTLY.
        THIS FUNCTION USES ARGON2 TO HASH THE KEY.
        """
        ph = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            salt_len=16,
            hash_len=32
        )
        return ph.hash(self.raw_key)
