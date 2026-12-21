import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class GroupID:
    """
    Csoport azonosító (UUID) titkosítása és visszafejtése AES-GCM segítségével.

    Az osztály célja, hogy a belső `UUID` alapú csoportazonosítót URL-ben is
    biztonságosan átadható, Base64 kódolt formára alakítsa, majd szükség esetén
    visszaállítsa eredeti UUID szöveges értékre.

    Meghívás példa:
    ``` python
        >>> from uuid import UUID
        >>> group_id_codec = GroupID()
        >>> encrypted = group_id_codec.encode(
        ...     UUID("12345678-1234-1234-1234-123456789abc")
        ... )
        >>> decrypted = group_id_codec.decode(encrypted)
        >>> decrypted
        '12345678-1234-1234-1234-123456789abc'
    ```
    Visszatérési értékek:
        - `encode(...)` -> `str`: URL-safe Base64 formátumú titkosított group ID.
        - `decode(...)` -> `str`: visszafejtett UUID.

    Lehetséges kivételek:
        - `ValidationError`: ha a bemeneti titkosított érték hibás
          (nem dekódolható, túl rövid, hitelesítés sikertelen, vagy hibás hosszú
          visszafejtett adat).
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.GROUP_KEY)

    def decode(self, group_id_encrypted: str) -> UUID:
        """Titkosított group ID visszafejtése UUID-ra"""
        try:
            payload = base64.urlsafe_b64decode(group_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError("Invalid encrypted group ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError("Encrypted group ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            group_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                "Encrypted group ID could not be authenticated.", extra={}
            ) from exc

        if len(group_id_raw) != 16:
            raise ValidationError("Decrypted group ID has invalid length.", extra={})

        return UUID(bytes=group_id_raw)

    def encode(self, group_id: UUID) -> str:
        """UUID típusú group ID titkosítása URL-safe Base64 stringgé."""
        group_id_raw = group_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, group_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
