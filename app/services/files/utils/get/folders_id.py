import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class FolderID:
    """
    Mappaazonosító (UUID) titkosítása és visszafejtése AES-GCM segítségével.

    Az osztály célja, hogy a belső `UUID` alapú mappaazonosítót URL-ben is
    biztonságosan átadható, Base64 kódolt formára alakítsa, majd szükség esetén
    visszaállítsa eredeti UUID szöveges értékre.

    Meghívás példa:
    ``` python
        >>> from uuid import UUID
        >>> folder_id_codec = FolderID()
        >>> encrypted = folder_id_codec.encode(
        ...     UUID("12345678-1234-1234-1234-123456789abc")
        ... )
        >>> decrypted = folder_id_codec.decode(encrypted)
        >>> decrypted
        '12345678-1234-1234-1234-123456789abc'
    ```
    Visszatérési értékek:
        - `encode(...)` -> `str`: URL-safe Base64 formátumú titkosított folder ID.
        - `decode(...)` -> `str`: visszafejtett UUID.

    Lehetséges kivételek:
        - `ValidationError`: ha a bemeneti titkosított érték hibás
          (nem dekódolható, túl rövid, hitelesítés sikertelen, vagy hibás hosszú
          visszafejtett adat).
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.FOLDERIDKEY)

    def decode(self, folder_id_encrypted: str) -> UUID:
        """Titkosított folder ID visszafejtése UUID objektummá."""
        try:
            payload = base64.urlsafe_b64decode(folder_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError("Invalid encrypted folder ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError("Encrypted folder ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            folder_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                "Encrypted folder ID could not be authenticated.", extra={}
            ) from exc

        if len(folder_id_raw) != 16:
            raise ValidationError("Decrypted folder ID has invalid length.", extra={})

        return UUID(bytes=folder_id_raw)

    def encode(self, folder_id: UUID) -> str:
        """UUID típusú folder ID titkosítása URL-safe Base64 stringgé."""
        folder_id_raw = folder_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, folder_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
