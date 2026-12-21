import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError, logger


class TaskIDCorver:
    """
    EZZEL VAN TASK_ID és a TASK_COMMENT_ID tikotítava.
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.TASK_KEY)

    def decode(self, task_id_encrypted: str) -> UUID:
        try:
            payload = base64.urlsafe_b64decode(task_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(message="Invalid encrypted task ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(message="Encrypted task ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            task__id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted task ID could not be authenticated.",
                extra={},
            ) from exc

        if len(task__id_raw) != 16:
            raise ValidationError(message="Decrypted task ID has invalid length.", extra={})

        return UUID(bytes=task__id_raw)

    def encode(self, task_id: UUID) -> str:
        logger.debug(False, {"id_type": type(task_id).__name__}, "Task ID kódolása.")
        task_id_raw = task_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, task_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
