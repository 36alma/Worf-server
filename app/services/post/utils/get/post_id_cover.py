import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import ValidationError, config


class PostIDCover:
    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.POST_KEY)

    def encode(self, post_id: UUID) -> str:
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, post_id.bytes, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")

    def decode(self, ip: str, post_id_encrypted: str) -> UUID:
        if not post_id_encrypted.strip():
            raise ValidationError(ip=ip, message="A post_id mező kötelező.", extra={})
        try:
            payload = base64.urlsafe_b64decode(post_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(ip=ip, message="A post_id mező formátuma hibás.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(ip=ip, message="A post_id mező formátuma hibás.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            post_id_raw = self.aesgcm.decrypt(nonce, ciphertext, associated_data=None)
        except InvalidTag as exc:
            raise ValidationError(ip=ip, message="A post_id mező hitelesítése sikertelen.", extra={}) from exc

        if len(post_id_raw) != 16:
            raise ValidationError(ip=ip, message="A post_id mező formátuma hibás.", extra={})

        return UUID(bytes=post_id_raw)
