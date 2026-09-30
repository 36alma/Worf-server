"""Az inbox-elemek tárolt tartalmának (cím, szöveg) titkosítása.

AES-256-GCM a `NOTIFICATION_DATA_KEY` kulccsal, véletlen nonce-szal. Az AAD (associated data) a mezőt, az elem
azonosítóját és a címzettet köti a titkosított szöveghez: egy adatbázis-szintű támadó sem tudja egy elem címét
átmásolni egy másik sorba, másik felhasználóhoz vagy a szöveg mezőbe - a visszafejtés ilyenkor `InvalidTag`-gel
elbukik."""
import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config

ENC_VERSION = 1
_AAD_PREFIX = b"worf.notification.inbox.v1|"


class InboxDecryptError(ValueError):
    """A tárolt inbox-tartalom nem fejthető vissza (sérült vagy manipulált adat, rossz kulcs)."""


class InboxContentCipher:
    def __init__(self) -> None:
        self._aesgcm = AESGCM(config.NOTIFICATION_DATA_KEY)

    @staticmethod
    def _aad(field: str, item_id: UUID, user_id: UUID) -> bytes:
        return _AAD_PREFIX + field.encode("ascii") + b"|" + item_id.bytes + user_id.bytes

    def encrypt(self, plaintext: str, *, field: str, item_id: UUID, user_id: UUID) -> str:
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext.encode("utf-8"), self._aad(field, item_id, user_id))
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, token: str, *, field: str, item_id: UUID, user_id: UUID, enc_version: int = ENC_VERSION) -> str:
        if enc_version != ENC_VERSION:
            raise InboxDecryptError(f"Ismeretlen titkosítási verzió: {enc_version}")
        try:
            payload = base64.urlsafe_b64decode(token.encode("ascii"))
        except (ValueError, binascii.Error) as exc:
            raise InboxDecryptError("Érvénytelen kódolású inbox-tartalom.") from exc
        if len(payload) < 28:
            raise InboxDecryptError("Az inbox-tartalom túl rövid.")
        try:
            raw = self._aesgcm.decrypt(payload[:12], payload[12:], self._aad(field, item_id, user_id))
        except InvalidTag as exc:
            raise InboxDecryptError("Az inbox-tartalom nem hitelesíthető.") from exc
        return raw.decode("utf-8")
