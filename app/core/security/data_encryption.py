import base64
import binascii
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from core import config


class DataEncryption:
    def __init__(self) -> None:
        self.raw_key: str = config.DATA_ENCRYPTION_KEY
        self.salt: bytes = config.DATA_ENCRYPTION_SALT
        self.key: bytes = self.__derive_key_from_password()

    def encrypt(self, data: str | bytes | bytearray) -> str:
        plaintext = self.__to_bytes(data)
        aesgcm = AESGCM(self.key)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)
        token = base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
        return token

    def decrypt(self, data: str | bytes | bytearray) -> str:
        raw = self.__decode_token(data)
        if len(raw) < 28:
            raise ValueError("Encrypted payload is too short to contain nonce and tag.")
        nonce = raw[:12]
        ciphertext = raw[12:]
        aesgcm = AESGCM(self.key)
        try:
            plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=None)
        except InvalidTag as exc:
            raise ValueError("Decryption failed: authentication tag mismatch.") from exc
        return plaintext.decode("utf-8")

    def __derive_key_from_password(self) -> bytes:
        """
        DO NOT CHANGE THIS FUNCTION. IF YOU DO, THE KEY WILL NOT BE DERIVED CORRECTLY.
        THIS FUNCTION USES PBKDF2 TO DERIVE THE KEY FROM THE PASSWORD.
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=100000,
        )
        return kdf.derive(self.raw_key.encode("utf-8"))

    def __to_bytes(self, data: Any) -> bytes:
        if isinstance(data, bytes | bytearray):
            return bytes(data)
        if isinstance(data, str):
            return data.encode("utf-8")
        raise TypeError("Encrypt expects text or bytes-like input.")

    def __decode_token(self, data: str | bytes | bytearray) -> bytes:
        try:
            return base64.urlsafe_b64decode(data)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Encrypted token is not valid base64.") from exc
