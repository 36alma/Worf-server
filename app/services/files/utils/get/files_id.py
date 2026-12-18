import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class FileID:
    """
    Fájlazonosító (UUID) titkosítása és visszafejtése AES-GCM segítségével.

    Az osztály célja, hogy a belső `UUID` alapú fájlazonosítót URL-ben is
    biztonságosan átadható, Base64 kódolt formára alakítsa, majd szükség esetén
    visszaállítsa eredeti UUID szöveges értékre.

    Meghívás példa:
    ``` python
        >>> from uuid import UUID
        >>> file_id_codec = FileID()
        >>> encrypted = file_id_codec.encode(
        ...     UUID("12345678-1234-1234-1234-123456789abc")
        ... )
        >>> decrypted = file_id_codec.decode(encrypted)
        >>> decrypted
        '12345678-1234-1234-1234-123456789abc'
    ```
    Visszatérési értékek:
        - `encode(...)` -> `str`: URL-safe Base64 formátumú titkosított file ID.
        - `decode(...)` -> `str`: visszafejtett UUID.

    Lehetséges kivételek:
        - `ValidationError`: ha a bemeneti titkosított érték hibás
          (nem dekódolható, túl rövid, hitelesítés sikertelen, vagy hibás hosszú
          visszafejtett adat).
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.FILESIDKEY)

    def decode(self, file_id_encrypted: str) -> UUID:
        """Titkosított file ID visszafejtése UUID objektummá."""
        try:
            payload = base64.urlsafe_b64decode(file_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError("Invalid encrypted file ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError("Encrypted file ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            file_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                "Encrypted file ID could not be authenticated.", extra={}
            ) from exc

        if len(file_id_raw) != 16:
            raise ValidationError("Decrypted file ID has invalid length.", extra={})

        return UUID(bytes=file_id_raw)

    def encode(self, file_id: UUID) -> str:
        """UUID típusú file ID titkosítása URL-safe Base64 stringgé."""
        file_id_raw = file_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, file_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
