import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class TaskHistoryCorver:
    """Task history azonosító titkosítása és visszafejtése."""

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.TASK_HISTORY_KEY)

    def decode(self, task_history_id_encrypted: str) -> UUID:
        try:
            payload = base64.urlsafe_b64decode(task_history_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(
                message="Invalid encrypted task history ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(message="Encrypted task history ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            task_history_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted task history ID could not be authenticated.",
                extra={},
            ) from exc

        if len(task_history_id_raw) != 16:
            raise ValidationError(message="Decrypted task history ID has invalid length.", extra={})

        return UUID(bytes=task_history_id_raw)

    def encode(self, task_history_id: UUID) -> str:
        task_history_id_raw = task_history_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, task_history_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
