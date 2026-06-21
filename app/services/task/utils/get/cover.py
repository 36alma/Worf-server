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
            raise ValidationError("Invalid encrypted task ID encoding.") from exc

        if len(payload) < 28:
            raise ValidationError("Encrypted task ID payload is too short.")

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
                "Encrypted task ID could not be authenticated."
            ) from exc

        if len(task__id_raw) != 16:
            raise ValidationError("Decrypted task ID has invalid length.")

        return UUID(bytes=task__id_raw)

    def encode(self, task_id: UUID) -> str:
        logger.debug(ip=False, e=f"TASK_ID_TYPE:{type(task_id)} TASK_ID:{task_id}")
        task_id_raw = task_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, task_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
