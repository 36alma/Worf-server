import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import ValidationError, config


class TOTP_Cover:
    """
    TOTP titok (secret) biztonságos titkosítása és visszafejtése AES-GCM módban.

    Az osztály célja, hogy a TOTP-hez használt érzékeny kulcs ne legyen
    plaintext formában adatbázisban vagy naplóban tárolva. A `encode` metódus
    a bemeneti secretet titkosítja, majd URL-safe Base64 formátumban adja
    vissza. A `decode` metódus ennek az ellenkezőjét végzi el.

    Mikor és miért használjuk:
        - Amikor a felhasználóhoz tartozó TOTP secretet tartósan kell tárolni.
        - Amikor szükséges az adatok bizalmassága és integritása is.
        - Amikor a secretet API-k között, karakterláncként szeretnénk továbbítani.

    Milyen problémát old meg:
        - Megakadályozza a TOTP secret közvetlen olvashatóságát.
        - Hitelesíti a titkosított payloadot (AES-GCM tag), így észlelhető a
          manipuláció vagy sérült adat.
        - Egységes hibakezelést ad `ValidationError` kivételeken keresztül.

    Attributes:
        aesgcm (AESGCM): A `config.TOTP_KEY` kulccsal inicializált AES-GCM
            titkosító/visszafejtő objektum.
    """

    def __init__(self) -> None:
        """
        Inicializálja a TOTP_Cover példányt AES-GCM kulccsal.

        Kötelező paraméter:
            - Nincs publikus konstruktorparaméter.

        Opcionális paraméter:
            - Nincs.

        Alapértelmezett értékek:
            - Nincsenek, mert a kulcsot a `config.TOTP_KEY` biztosítja.

        Raises:
            ValueError: Ha a `config.TOTP_KEY` mérete/értéke nem megfelelő
                az AES-GCM inicializáláshoz.
            TypeError: Ha a `config.TOTP_KEY` típusa nem bytes-szerű.
        """
        self.aesgcm = AESGCM(config.TOTP_KEY)

    def decode(self, totp_secret_encrypted: str) -> str:
        """
        Titkosított TOTP secret visszafejtése URL-safe Base64 szövegből.

        A metódus a bemenetet Base64-ből dekódolja, szétválasztja nonce-ra és
        ciphertextre, majd AES-GCM-mel visszafejti. A visszafejtett bytes
        tartalmat UTF-8 sztringgé alakítja.

        Args:
            totp_secret_encrypted (str): A korábban `encode` által előállított
                URL-safe Base64 karakterlánc. Kötelező paraméter.

        Returns:
            str: A visszafejtett TOTP secret (nem üres UTF-8 sztring).

        Raises:
            ValidationError: Ha a bemenet nem érvényes Base64 formátumú.
            ValidationError: Ha a dekódolt payload túl rövid (nonce/tag hiány).
            ValidationError: Ha az AES-GCM hitelesítés sikertelen
                (`InvalidTag`), azaz az adat sérült vagy manipulált.
            ValidationError: Ha a visszafejtett bytes nem érvényes UTF-8.
            ValidationError: Ha a visszafejtett secret üres.

        Example:
            >>> cover = TOTP_Cover()
            >>> encrypted = cover.encode("JBSWY3DPEHPK3PXP")
            >>> cover.decode(encrypted)
            'JBSWY3DPEHPK3PXP'
        """
        try:
            payload = base64.urlsafe_b64decode(totp_secret_encrypted.encode("utf-8"))
        except (ValueError, binascii.Error) as exc:
            raise ValidationError(
                message="Invalid encrypted TOTP secret encoding.", extra={}) from exc

        if len(payload) < 28:
            raise ValidationError(
                message="Encrypted TOTP secret payload is too short.", extra={})

        nonce = payload[:12]
        ciphertext = payload[12:]
        try:
            totp_secret_raw = self.aesgcm.decrypt(
                nonce,
                ciphertext,
                associated_data=None,
            )
        except InvalidTag as exc:
            raise ValidationError(
                message="Encrypted TOTP secret could not be authenticated.", extra={}) from exc

        try:
            totp_secret = totp_secret_raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError(
                message="Decrypted TOTP secret has invalid encoding.", extra={}) from exc

        if not totp_secret:
            raise ValidationError(
                message="Decrypted TOTP secret is empty.", extra={})

        return totp_secret

    def encode(self, totp_secret: str) -> str:
        """
        TOTP secret titkosítása URL-safe Base64 karakterlánccá.

        A metódus ellenőrzi, hogy a bemenet nem üres sztring, majd UTF-8 bytes
        formára alakítja, 12 bájtos véletlen nonce-ot generál, AES-GCM-mel
        titkosít, végül a `nonce + ciphertext` összeállítást URL-safe Base64
        karakterláncként adja vissza.

        Args:
            totp_secret (str): A titkosítandó TOTP secret. Kötelező, nem üres
                sztring (a széleken lévő whitespace eltávolításra kerül).

        Returns:
            str: URL-safe Base64 formátumú titkosított payload.

        Raises:
            ValidationError: Ha a `totp_secret` üres/whitespace.

        Example:
            >>> cover = TOTP_Cover()
            >>> encrypted = cover.encode("JBSWY3DPEHPK3PXP")
            >>> isinstance(encrypted, str)
            True
        """
        if not totp_secret.strip():
            raise ValidationError(
                message="TOTP secret must be a non-empty string.", extra={})

        totp_secret_raw = totp_secret.strip().encode("utf-8")
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, totp_secret_raw, associated_data=None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")
