import base64
import binascii
import os
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config, ValidationError


class RoleID:
    """
    Role azonosítók (UUID) biztonságos kódolását és dekódolását végző segédosztály.

    Az osztály AES-GCM titkosítással alakít át egy belső UUID role azonosítót
    URL-safe Base64 sztringgé, majd szükség esetén vissza UUID-vá. Ezzel a
    nyers azonosító nem kerül közvetlenül külső felületekre (pl. URL, API payload),
    miközben a dekódolás során az adatok hitelessége is ellenőrzésre kerül.

    Mikor és miért használjuk:
    - Külső kliensek felé átadott role azonosítók maszkolására.
    - Azonosító-manipuláció elleni védelemre (AES-GCM auth tag ellenőrzés).
    - Egységes, URL-barát azonosító formátum kialakítására.

    Milyen problémát old meg:
    - Elrejti a belső, nyers UUID-ket.
    - Kiszűri a sérült vagy hamisított titkosított azonosítókat.
    - Egyszerűsíti az encode/decode folyamatot egy újrahasznosítható komponensben.

    Attributes:
        aesgcm (AESGCM): A `config.ROLE_KEY` kulccsal inicializált AES-GCM objektum.
    """

    def __init__(self) -> None:
        """
        Inicializálja a titkosító objektumot a konfigurációban megadott kulccsal.

        Paraméterek:
            Nincs konstruktor paraméter.

        Kötelező vs opcionális:
            - Kötelező külső előfeltétel: `config.ROLE_KEY` megfelelően legyen beállítva.
            - Opcionális paraméter nincs.

        Alapértelmezett értékek:
            - Nincs közvetlen konstruktor paraméter, ezért nincs alapértelmezett érték.
            - A kulcs forrása a globális konfiguráció (`config.ROLE_KEY`).

        Raises:
            ValueError: Ha a kulcsméret nem megfelelő az AESGCM számára
                (a várt méret 16, 24 vagy 32 byte).
        """
        self.aesgcm = AESGCM(config.ROLE_KEY)

    def decode(self, role_id_encrypted: str) -> UUID:
        """
        Titkosított role azonosító visszafejtése UUID objektummá.

        A metódus URL-safe Base64 dekódolást végez, majd a payload első 12 byte-ját
        nonce-ként használja, a maradék részt pedig AES-GCM ciphertextként fejti vissza.
        A hitelesítési címke ellenőrzése automatikusan megtörténik.

        Args:
            role_id_encrypted (str): URL-safe Base64 formátumú titkosított role ID.
                Kötelező paraméter.

        Returns:
            UUID: A visszafejtett role azonosító UUID formában.

        Raises:
            ValidationError:
                - Ha a bemenet nem dekódolható érvényes URL-safe Base64-ként.
                - Ha a payload túl rövid (nonce + legalább minimális ciphertext hiányzik).
                - Ha az AES-GCM hitelesítés megbukik (pl. sérült vagy manipulált adat).
                - Ha a visszafejtett byte tömb hossza nem 16 (nem érvényes UUID hossz).

        Example:
            >>> from uuid import uuid4
            >>> service = RoleID()
            >>> token = service.encode(uuid4())
            >>> service.decode(token)
            UUID('...')
        """
        try:
            payload = base64.urlsafe_b64decode(role_id_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(message="Invalid encrypted role ID encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(message="Encrypted role ID payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            role_id_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted role ID could not be authenticated.", extra={}
            ) from exc

        if len(role_id_raw) != 16:
            raise ValidationError(message="Decrypted role ID has invalid length.", extra={})

        return UUID(bytes=role_id_raw)

    def encode(self, role_id: UUID) -> str:
        """
        UUID típusú role azonosító titkosítása URL-safe Base64 sztringgé.

        A metódus 12 byte-os véletlen nonce-ot generál, majd AES-GCM módban titkosítja
        a UUID nyers byte reprezentációját. A visszaadott érték a `nonce + ciphertext`
        URL-safe Base64 kódolása.

        Args:
            role_id (UUID): A titkosítandó role azonosító UUID formában.
                Kötelező paraméter.

        Returns:
            str: URL-safe Base64 formátumú titkosított role azonosító.

        Raises:
            AttributeError: Ha a `role_id` nem UUID-szerű objektum, és nincs `.bytes`
                attribútuma.
            Exception: Alacsony szintű kriptográfiai hiba esetén (ritka) továbbterjedhet.

        Example:
            >>> from uuid import uuid4
            >>> service = RoleID()
            >>> encrypted = service.encode(uuid4())
            >>> isinstance(encrypted, str)
            True
        """
        role_id_raw = role_id.bytes
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, role_id_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
