from fastapi import HTTPException

from .logger import logger
import traceback

# ERROR HANDLING CLASSES


class AppError(Exception):
    """Általános alkalmazáshiba.
    Akkor vesd be, ha egyik specifikusabb kivétel sem illik a helyzetre."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=500, detail="Application error occurred.")


class ConfigError(Exception):
    """Konfigurációs vagy környezeti probléma.
    Használd, ha kötelező beállítás hiányzik, hibás vagy nem érhető el."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=500, detail="Configuration error.")


class ValidationError(Exception):
    """A bemenet nem felel meg a validációs szabályoknak.
    Ezzel állítsd le a feldolgozást még mielőtt downstream rendszerekhez érne."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=422, detail="Validation failed.")


class DatabaseError(Exception):
    """Váratlan adatbázishiba.
    Akkor használd, ha a driver hibát ad, de nem rekordhoz köthető."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=500, detail="Database error.")


class DatabaseRecordError(Exception):
    """Rekord mentése vagy frissítése közben fellépő hiba.
    Vesd be, ha a művelet ütközik integritási szabályokkal vagy tranzakciós
    problémával, és a rekord nem menthető."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(
            status_code=409,
            detail="Unable to save the record. Please try again later.")


class RecordNotFoundError(Exception):
    """A keresett rekord nem létezik.
    Vesd be, ha a lekérdezés nem talál adatot és ez kivételes helyzet."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=404, detail="Record not found.")


class DuplicateEntryError(Exception):
    """Egyediség vagy üzleti szabály sérül.
    Használd, ha a művelet ütközik a már meglévő adatokkal."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=409, detail="Duplicate entry.")


class FileError(Exception):
    """Általános fájlkezelési probléma.
    Akkor használd, ha hiba van, de nincs specifikusabb kivétel."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=500, detail="File error.")


class FileFormatError(Exception):
    """A fájl tartalma nem felel meg az elvárt sémának vagy kódolásnak.
    Vesd be, ha a parser vagy dekóder elutasítja a fájlt."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=422, detail="Invalid file format.")


class FileAccessError(Exception):
    """Jogosultság vagy útvonal akadályozza a fájl elérését.
    Használd, ha a fájl nem nyitható meg olvasásra/írásra."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=403, detail="File access denied.")


class BusinessRuleError(Exception):
    """Üzleti szabály sérül a validáció után.
    Vesd be, ha a kérés szerkezetileg jó, de a domain szabályai tiltják."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=409, detail="Business rule violation.")


class MissingPrerequisites(Exception):
    """Hiányzó előfeltételek / függőségek miatt a művelet nem futtatható.
    Vesd be, ha a kérés vagy művelet logikailag értelmezhető,
    de nem áll rendelkezésre a szükséges környezet, erőforrás,
    konfiguráció vagy projektstruktúra a végrehajtáshoz."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=412, detail="Missing prerequisites for operation.")

# WARNING:


class ConnectionError(Exception):
    """A hálózat nem érhető el vagy a távoli szolgáltatás elutasította a kapcsolatot.
    Használd, ha a próbálkozások elfogytak és beavatkozás kell."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.warning(ip, message)
        raise HTTPException(status_code=503, detail="Service unavailable due to connection error.")


class RateLimitError(Exception):
    """A külső API limitálta a kéréseket.
    Jelezd vele, hogy vissza kell venni vagy késleltetett újrapróbálkozás kell."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.warning(ip, message)
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")


class UnsafeOperationError(Exception):
    """Potenciálisan veszélyes művelet észlelve.
    Használd, ha a művelet biztonsági kockázatot jelenthet."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.warning(ip, message)
        raise HTTPException(status_code=400, detail="Unsafe operation blocked.")


# AUTH ERRORS
class AuthenticationError(Exception):
    """A felhasználó azonosítása nem sikerült.
    Használd, ha az ok nem tisztázható biztonságosan vagy érzékeny."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "AuthenticationError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=401, detail="Authentication failed.")


class InvalidTokenError(Exception):
    """A token hibás, lejárt vagy visszavont.
    Vesd be, ha a token feldolgozása vagy ellenőrzése sikertelen."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "InvalidTokenError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=401, detail="Invalid or expired token.")


class TokenFraudError(Exception):
    """A token többszörös felhasználása vagy visszaélésszerű használata.
    Vesd be, ha ugyanazt a tokent többször próbálják felhasználni vagy csalás gyanúja merül fel."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "TokenFraudError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=409, detail="Token reuse or fraud detected.")

class UserNotFoundError(Exception):
    """A felhasználói rekord nem található.
    Használd, ha a megadott azonosítók nem egyeznek ismert felhasználóval."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "UserNotFoundError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=404, detail="User not found.")


class PermissionDeniedError(Exception):
    """A felhasználó be van jelentkezve, de nincs jogosultsága.
    Vesd be, ha ACL/RBAC szabály tiltja a műveletet."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "PermissionDeniedError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=403, detail="Permission denied.")


class InvalidCredentialsError(Exception):
    """A megadott felhasználónév/jelszó páros hibás.
    Használd, ha konkrét hitelesítési adat ütközik, de nem akarsz részleteket kiadni."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "InvalidCredentialsError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=401, detail="Invalid credentials.")


class SessionExpiredError(Exception):
    """A munkamenet létezik, de lejárt vagy kijelentkeztek.
    Ezzel jelezd, hogy újra kell autentikálni."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "SessionExpiredError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=440, detail="Session expired.")


class UserIsInactive(Exception):
    """A felhasználói fiók inaktív vagy tiltott."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "UserIsInactive", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=403, detail="Account is inactive")


class UserTOTPMismatch(Exception):
    """A megadott TOTP kód nem egyezik az elvárttal."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "UserTOTPMismatch", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=401, detail="Invalid TOTP code")


class User2faDisable(Exception):
    """A kétlépcsős azonosítás nem tiltható le."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "User2faDisable", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=409, detail="Two-factor authentication cannot be disabled")


class User2faTypeError(Exception):
    """Érvénytelen kétlépcsős azonosítási típus."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "User2faTypeError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=409, detail="Invalid two-factor authentication type")


class UserTotpFormatError(Exception):
    """A TOTP kód formátuma hibás."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip, "UserTotpFormatError", message)
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=422, detail="TOTP code has an invalid format")


class UserFeatureNotEnabledError(Exception):
    """
    A felhasznlónak nincs be kapcsolva a fukció
    """

    def __init__(self, message: str, feature: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.auth(ip=ip, types="UserFeatureNotEnabledError", e=f"[{feature}] {message}")
        logger.debug(True, traceback.extract_stack())
        raise HTTPException(status_code=403, detail=f"Feature '{feature}' is not enabled")


# MAIL ERRORS
class MailError(Exception):
    """Általános levelezési probléma.
    Használd, ha a levélküldés nem sikerült, de nincs specifikusabb kivétel."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=500, detail="Mail error.")


class MailConfigurationError(Exception):
    """Hibás vagy hiányzó levelezési konfiguráció.
    Vesd be, ha a környezeti változók vagy beállítások nem megfelelőek."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=500, detail="Mail configuration error.")


class MailSendError(Exception):
    """A levélküldés sikertelen.
    Használd, ha a SMTP szerver vagy API nem fogadta el a levelet."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=502, detail="Mail send failed.")


class MailTemplateError(Exception):
    """A levélsablon feldolgozása sikertelen.
    Vesd be, ha a sablon hiányzik vagy hibásan van formázva."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=500, detail="Mail template error.")


class MailConnectionError(Exception):
    """Nem sikerült kapcsolódni a levelező szerverhez.
    Használd, ha hálózati probléma vagy szerver elérhetetlenség miatt nem jött létre kapcsolat."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=503, detail="Mail server unavailable.")


class MailAuthenticationError(Exception):
    """A levelező szerverre történő hitelesítés sikertelen.
    Vesd be, ha a megadott felhasználónév/jelszó páros hibás vagy a szerver elutasította."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=401, detail="Mail authentication failed.")


class MailRecipientError(Exception):
    """A címzett e-mail címe érvénytelen vagy elutasított.
    Használd, ha a címzett formátuma hibás vagy a szerver nem fogadja el."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=422, detail="Invalid mail recipient.")


class MailTimeoutError(Exception):
    """A levelező művelet időtúllépés miatt megszakadt.
    Használd, ha a szerver nem válaszolt a megadott időn belül."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.mail(ip, message)
        raise HTTPException(status_code=504, detail="Mail operation timed out.")


class TelegramError(Exception):
    """A Telegram olyan hibába ütközött, amelyre nincs külön kivétel."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=502, detail="Telegram service error.")


class PushSendError(Exception):
    """
    Kivétel, amely akkor kerül dobásra,
    ha a push értesítés küldése közben hiba történik.
    """

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.error(ip, message)
        raise HTTPException(status_code=502, detail="Push notification send failed.")


class DeviceIsNotFound(Exception):
    """
    Az eszköz nem található.
    Vesd be, ha a lekérdezés nem talál adatot és ez kivételes helyzet.
    """

    def __init__(self, message: str, type: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.auth(ip, type, message)
        raise HTTPException(status_code=404, detail="Device not found.")


class InvalidMultiFactorTypeError(Exception):
    """
    A megadott multi factor type nem érvényes.
    """

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.auth(ip, types="InvalidMultiFactorTypeError", e=message)
        raise HTTPException(status_code=409, detail="Invalid multi-factor authentication type.")


class InvalidMultiFactorNumberError(Exception):
    """
    A megadott TOTP kód nem érvényes.
    """

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.auth(ip, types="InvalidMultiFactorNumberError", e=message)
        raise HTTPException(status_code=401, detail="Invalid multi-factor verification code.")


class InvalidClientError(Exception):
    """
    Érvénytelen kliens hitelesítő adatok.

    Akkor dobjuk, ha a kliens autentikáció sikertelen (pl. ismeretlen client_id VAGY rossz client_secret).
    Biztonsági okból ugyanazt a választ adjuk mindkét esetre (ne lehessen client_id-t enumerálni).
    """

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.auth(ip, types="InvalidClientError", e=message)
        raise HTTPException(status_code=401, detail="Client authentication failed.")


class GroupNotFound(Exception):
    """A kért csoport nem található.
    Vesd be, ha a megadott azonosítóval nincs elérhető csoport."""

    def __init__(self, message: str, ip: str | bool = False) -> None:
        super().__init__(message)
        logger.debug(True, traceback.extract_stack())
        logger.auth(ip, "GroupNotFound", e=message)
        raise HTTPException(status_code=404, detail="Group not found.")

class FeatureDisabledError(Exception):
    """A kért funkció jelenleg le van tiltva.
    Vesd be, ha egy funkció vagy szolgáltatás nem elérhető a konfiguráció miatt."""

    def __init__(self, message: str, ip: str | bool = False,client_message:str="This feature is disabled.") -> None:
        super().__init__(message)
        logger.access(ip=ip,e=message)
        raise HTTPException(status_code=503,detail=client_message)