import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError, logger


class MeetingMinutesIDCorver:
    """
    EZZEL VAN a jegyzőkönyv modul összes id-je (MEETING_MINUTES_ID,
    AGENDA_ITEM_ID, ACTION_ITEM_ID, PARTICIPANT_ID, ATTACHMENT_ID,
    MEETING_MINUTES_HISTORY_ID) titkosítva - egy közös kulccsal, a
    TaskIDCorver mintájára (ami is egy kulccsal kódolja a Task.id-t és a
    TaskComment.id-t is).
    """

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.MEETING_MINUTES_KEY)

    def decode(self, minutes_id_encrypted: str) -> UUID:
        try:
            payload = base64.urlsafe_b64decode(minutes_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(message="Invalid encrypted meeting minutes ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(message="Encrypted meeting minutes ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            minutes_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted meeting minutes ID could not be authenticated.",
                extra={},
            ) from exc

        if len(minutes_id_raw) != 16:
            raise ValidationError(message="Decrypted meeting minutes ID has invalid length.", extra={})

        return UUID(bytes=minutes_id_raw)

    def encode(self, minutes_id: UUID) -> str:
        logger.debug(False, {"id_type": type(minutes_id).__name__}, "Meeting minutes ID kódolása.")
        minutes_id_raw = minutes_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, minutes_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
