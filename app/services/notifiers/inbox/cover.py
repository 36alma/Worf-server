import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class NotificationIDCorver:
    """Az inbox-elemek átlátszatlan (opaque) azonosítója a `NOTIFICATION_KEY` kulccsal, a többi domain
    (`MeetingMinutesIDCorver`, `TaskIDCorver`) mintájára. Véletlen nonce-ot használ, így ugyanaz az elem minden
    kódoláskor más szöveget ad: az azonosítót csak visszaküldendő "fogantyúként" szabad kezelni, összehasonlítani
    csak dekódolva lehet."""

    def __init__(self) -> None:
        self.aesgcm = AESGCM(config.NOTIFICATION_KEY)

    def decode(self, notification_id_encrypted: str, ip: str | bool = False) -> UUID:
        try:
            payload = base64.urlsafe_b64decode(notification_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(ip=ip, extra={}, message="Érvénytelen kódolású értesítés azonosító.") from exc

        if len(payload) < 28:
            raise ValidationError(ip=ip, extra={}, message="Az értesítés azonosító túl rövid.")

        try:
            raw = self.aesgcm.decrypt(payload[:12], payload[12:], associated_data=None)
        except InvalidTag as exc:
            raise ValidationError(ip=ip, extra={}, message="Az értesítés azonosító nem hitelesíthető.") from exc

        if len(raw) != 16:
            raise ValidationError(ip=ip, extra={}, message="Az értesítés azonosító hossza érvénytelen.")
        return UUID(bytes=raw)

    def encode(self, notification_id: UUID) -> str:
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, notification_id.bytes, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
