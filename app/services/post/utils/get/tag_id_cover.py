import base64
import binascii
import hashlib
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import ValidationError, config


class PostTagIDCover:
    _LABEL = b"post-tag-id"
    _NAME = "címke"

    """Címke azonosító titkosítása. Külön kulcsot használ (a `POST_KEY`-ből származtatva), hogy
    a post/kategória azonosítók ne legyenek felcserélhetők a címke azonosítókkal."""

    def __init__(self) -> None:
        self.aesgcm = AESGCM(hashlib.sha256(config.POST_KEY + self._LABEL).digest())

    def encode(self, tag_id: UUID) -> str:
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, tag_id.bytes, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")

    def decode(self, ip: str, tag_id_encrypted: str) -> UUID:
        if not tag_id_encrypted.strip():
            raise ValidationError(ip=ip, message=f"A(z) {self._NAME} azonosító kötelező.", extra={})
        try:
            payload = base64.urlsafe_b64decode(tag_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(ip=ip, message=f"Érvénytelen {self._NAME} azonosító formátum.", extra={}) from exc
        if len(payload) < 28:
            raise ValidationError(ip=ip, message=f"A titkosított {self._NAME} azonosító túl rövid.", extra={})
        try:
            raw = self.aesgcm.decrypt(payload[:12], payload[12:], associated_data=None)
        except InvalidTag as exc:
            raise ValidationError(ip=ip, message=f"A(z) {self._NAME} azonosító nem hitelesíthető.", extra={}) from exc
        if len(raw) != 16:
            raise ValidationError(ip=ip, message=f"A visszafejtett {self._NAME} azonosító hossza érvénytelen.", extra={})
        return UUID(bytes=raw)


class PostCommentIDCover(PostTagIDCover):
    """Hozzászólás azonosító titkosítása (a címkétől és a posttól eltérő, származtatott kulccsal)."""
    _LABEL = b"post-comment-id"
    _NAME = "hozzászólás"
