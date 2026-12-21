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
    """AES-256-GCM alapú mezőszintű titkosítás PBKDF2-ből származtatott kulccsal.

    A titkosított adat formátuma: ``urlsafe_base64(nonce[12] + ciphertext + tag)``.

    Attributes:
        raw_key (str): A ``config``-ból érkező nyers titkosítási jelszó.
        salt (bytes): A kulcsszármaztatás sója.
        key (bytes): A származtatott 32 bájtos AES kulcs.
    """

    def __init__(self) -> None:
        """Beolvassa a konfigurációt és származtatja az AES kulcsot.

        Returns:
            None
        """
        self.raw_key: str = config.DATA_ENCRYPTION_KEY
        self.salt: bytes = config.DATA_ENCRYPTION_SALT
        self.key: bytes = self.__derive_key_from_password()

    def encrypt(self, data: str | bytes | bytearray) -> str:
        """Titkosítja az adatot véletlen nonce-szal (AES-GCM).

        Args:
            data (str | bytes | bytearray): A titkosítandó szöveg vagy bájtsor.

        Returns:
            str: URL-biztos base64 token (nonce + titkosított adat + tag).

        Raises:
            TypeError: Ha ``data`` nem szöveg és nem bájtszerű típus.
        """
        plaintext = self.__to_bytes(data)
        aesgcm = AESGCM(self.key)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)
        token = base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
        return token

    def decrypt(self, data: str | bytes | bytearray) -> str:
        """Visszafejti az ``encrypt`` által előállított tokent.

        Args:
            data (str | bytes | bytearray): Az URL-biztos base64 token.

        Returns:
            str: A visszafejtett UTF-8 szöveg.

        Raises:
            ValueError: Érvénytelen base64, túl rövid adat vagy hibás
                hitelesítő tag (módosított / rossz kulcsú adat) esetén.
        """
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

        Returns:
            bytes: A 32 bájtos kulcs (PBKDF2-HMAC-SHA256, 100 000 iteráció).
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=100000,
        )
        return kdf.derive(self.raw_key.encode("utf-8"))

    def __to_bytes(self, data: Any) -> bytes:
        """Szöveget vagy bájtszerű értéket ``bytes``-ra alakít.

        Args:
            data (Any): ``str``, ``bytes`` vagy ``bytearray`` érték.

        Returns:
            bytes: A bemenet UTF-8 / bájt reprezentációja.

        Raises:
            TypeError: Nem támogatott bemeneti típus esetén.
        """
        if isinstance(data, bytes | bytearray):
            return bytes(data)
        if isinstance(data, str):
            return data.encode("utf-8")
        raise TypeError("Encrypt expects text or bytes-like input.")

    def __decode_token(self, data: str | bytes | bytearray) -> bytes:
        """URL-biztos base64 tokent bájtokká dekódol.

        Args:
            data (str | bytes | bytearray): A base64 kódolt token.

        Returns:
            bytes: A dekódolt nyers bájtok (nonce + ciphertext + tag).

        Raises:
            ValueError: Ha a token nem érvényes base64.
        """
        try:
            return base64.urlsafe_b64decode(data)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Encrypted token is not valid base64.") from exc
