from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from datetime import datetime
from ..errorhandel import AuthenticationError


class PasswordManger():
    """Jelszókezelő: Argon2 hash, ellenőrzés, egyszeri token és lejárat generálás.

    Attributes:
        ph (PasswordHasher): Az Argon2 ``PasswordHasher`` példány.
    """

    def __init__(self) -> None:
        """Létrehozza az alapértelmezett paraméterű Argon2 hashert.

        Returns:
            None
        """
        self.ph = PasswordHasher()

    def Check(self, db_passsword: str, user_password: str) -> bool:
        """Összeveti a megadott jelszót az adatbázisban tárolt hash-sel.

        Args:
            db_passsword (str): Az adatbázisban tárolt Argon2 hash.
            user_password (str): A felhasználó által megadott nyers jelszó.

        Returns:
            bool: ``True`` ha egyezik, ``False`` ha nem.

        Raises:
            AuthenticationError: Ha az ellenőrzés közben váratlan hiba lép fel
                (pl. hibás hash formátum).
        """
        try:
            self.ph.verify(hash=db_passsword, password=user_password)
            return True
        except VerifyMismatchError:
            return False
        except Exception as exc:
            raise AuthenticationError(
                "Ismeretlen hiba történt a jelszó ellenőrzése során.",
                {"error_type": type(exc).__name__, "error_message": str(exc)})

    def Hasher(self, password: str) -> str:
        """Argon2 hash-t készít a jelszóból.

        Args:
            password (str): A nyers jelszó.

        Returns:
            str: A sózott Argon2 hash.
        """
        return self.ph.hash(password=password)

    def GenerateToken(self) -> str:
        """Kriptográfiailag biztonságos, URL-biztos véletlen tokent generál.

        Returns:
            str: 32 bájt entrópiájú ``urlsafe`` token.
        """
        import secrets
        return secrets.token_urlsafe(32)

    def TokenExpireTime(self, minutes: int) -> "datetime":
        """Kiszámolja a token lejárati időpontját.

        Args:
            minutes (int): Az érvényességi idő percben.

        Returns:
            datetime: A jelenlegi idő + ``minutes``, a ``config`` időzónájában
            (tz-aware).
        """
        from datetime import datetime, timedelta
        from core import config
        # tz-aware, konzisztensen a tz-aware DateTime(True) oszlopokkal (elkerüli a
        # naive/aware összehasonlítási TypeError-t).
        return datetime.now(config.Timezone_OBJ) + timedelta(minutes=minutes)


passwordmanger = PasswordManger()
