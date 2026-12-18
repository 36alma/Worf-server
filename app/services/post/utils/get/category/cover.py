import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class PostCategoryIDCover():
    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.POST_CATEGORY_KEY)

    def decode(self, post_category_encrypted: str) -> UUID:
        """Titkosított Post Category  ID visszafejtése UUID-ra"""
        try:
            payload = base64.urlsafe_b64decode(post_category_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError("Invalid encrypted Post Category  ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError("Encrypted Post Category  ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            post_category_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                "Encrypted Post Category  ID could not be authenticated.", extra={}
            ) from exc

        if len(post_category_id_raw) != 16:
            raise ValidationError("Decrypted Post Category ID has invalid length.", extra={})

        return UUID(bytes=post_category_id_raw)

    def encode(self, post_category_id: UUID) -> str:
        """UUID típusú Post Category ID titkosítása URL-safe Base64 stringgé."""
        post_category_id_raw = post_category_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, post_category_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
