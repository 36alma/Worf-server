import os
import base64
from argon2 import PasswordHasher
import re
from argon2.exceptions import VerifyMismatchError


class Token():
    """Argon2id-hash alapú, átlátszatlan (opaque) tokenek kezelése.

    Attributes:
        ph (PasswordHasher): Erősített Argon2id hasher (t=3, m=64 MiB, p=4).
        ARGON2ID_PATTERN (re.Pattern[str]): Az érvényes Argon2id hash formátuma.
    """

    def __init__(self) -> None:
        """Beállítja az Argon2id hashert és a formátum-ellenőrző mintát.

        Returns:
            None
        """
        self.ph = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            salt_len=16,
            hash_len=32
        )
        self.ARGON2ID_PATTERN = re.compile(
            r'^\$argon2id\$v=19\$m=\d+,t=\d+,p=\d+\$[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+$')

    def hash_check(self, hash: str) -> bool:
        """Ellenőrzi, hogy a szöveg érvényes Argon2id hash formátumú-e.

        Args:
            hash (str): A vizsgálandó szöveg.

        Returns:
            bool: ``True`` ha teljes egészében illeszkedik az Argon2id mintára.
        """
        return bool(self.ARGON2ID_PATTERN.fullmatch(hash))

    def create_token(self) -> str:
        """Új véletlen tokent állít elő és hash-eli.

        Returns:
            str: A 64 véletlen bájtból képzett token Argon2id hash-e.
        """
        return self.hasher(base64.urlsafe_b64encode(s=os.urandom(64)).decode())

    def hasher(self, hash: str) -> str:
        """Argon2id-vel hash-eli a megadott szöveget.

        Args:
            hash (str): A hash-elendő szöveg (nyers token).

        Returns:
            str: Az Argon2id hash.
        """
        return self.ph.hash(hash)

    def token_check(self, UserTokenHash: str, DBTokenHash: str) -> bool:
        """Összeveti a felhasználó által küldött és az adatbázisban tárolt tokent.

        Args:
            UserTokenHash (str): A kliens által küldött token (Argon2id formátum).
            DBTokenHash (str): Az adatbázisban tárolt token hash.

        Returns:
            bool: ``True`` ha mindkettő érvényes formátumú és egyezik,
            egyébként ``False``.
        """
        if self.hash_check(UserTokenHash) and self.hash_check(DBTokenHash):
            try:
                self.ph.verify(DBTokenHash, UserTokenHash)
                return True
            except VerifyMismatchError:
                return False
        else:
            return False


token = Token()
