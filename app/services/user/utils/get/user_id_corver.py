import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class UserID:
    """
    Felhasznaloi azonosito (UUID) titkositasa es visszafejtese AES-GCM alapon.

    Az osztaly ket publikus muveletet ad:
    - `encode(user_id)`: UUID -> URL-safe Base64 string
    - `decode(user_id_encrypted)`: URL-safe Base64 string -> UUID

    A kodolas/visszafejtes a `config.USER_KEY` kulcsot hasznalja.
    A payload formatuma: `nonce(12 byte) + ciphertext+tag`, majd Base64 URL-safe.

    Hasznalati pelda:
        ```python
        from uuid import UUID
        from services.user.utils.get.user_id_corver import UserID

        codec = UserID()
        token = codec.encode(UUID("12345678-1234-5678-1234-567812345678"))
        user_id = codec.decode(token)
        ```

    Visszateresi ertekek:
    - `encode(...)` -> `str`
    - `decode(...)` -> `UUID`

    Lehetseges kivetelek:
    - `ValidationError`: ervenytelen Base64 formatum, rovid payload, hitelesitesi hiba,
      vagy hibas visszafejtett UUID meret.
    - `ValueError`: ha a `config.USER_KEY` hossza nem tamogatott AES-GCM kulcshossz.
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.USER_KEY)

    def decode(self, user_id_encrypted: str) -> UUID:
        """
        Titkositott user ID string visszafejtese UUID ertekké.

        Args:
            user_id_encrypted (str): URL-safe Base64 kodolt, titkositott user azonosito.

        Returns:
            UUID: A visszafejtett felhasznaloi azonosito.

        Raises:
            ValidationError: Ha a bemenet nem dekodolhato, hitelesitesi hiba tortenik,
                vagy a visszafejtett adat nem 16 byte.
        """
        try:
            payload = base64.urlsafe_b64decode(user_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(message="Invalid encrypted user ID encoding.", extra={"error_type": type(exc).__name__}) from exc

        if len(payload) < 28:
            raise ValidationError(message="Encrypted user ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            user_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted user ID could not be authenticated.",
                extra={"error_type": type(exc).__name__},
            ) from exc

        if len(user_id_raw) != 16:
            raise ValidationError(message="Decrypted user ID has invalid length.", extra={})

        return UUID(bytes=user_id_raw)

    def encode(self, user_id: UUID) -> str:
        """
        UUID tipusu user ID titkositasa URL-safe Base64 stringge.

        Args:
            user_id (UUID): A titkositando felhasznaloi azonosito.

        Returns:
            str: URL-safe Base64 formatumu titkositott token.
        """
        user_id_raw = user_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, user_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
