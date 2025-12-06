from .logger import logger
from fastapi import HTTPException
# ERROR HANDLING CLASSES
class AppError(Exception):
    """Általános alkalmazáshiba.
    Akkor vesd be, ha egyik specifikusabb kivétel sem illik a helyzetre."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class ConfigError(Exception):
    """Konfigurációs vagy környezeti probléma.
    Használd, ha kötelező beállítás hiányzik, hibás vagy nem érhető el."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)


class ValidationError(Exception):
    """A bemenet nem felel meg a validációs szabályoknak.
    Ezzel állítsd le a feldolgozást még mielőtt downstream rendszerekhez érne."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class DatabaseError(Exception):
    """Váratlan adatbázishiba.
    Akkor használd, ha a driver hibát ad, de nem rekordhoz köthető."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class RecordNotFoundError(Exception):
    """A keresett rekord nem létezik.
    Vesd be, ha a lekérdezés nem talál adatot és ez kivételes helyzet."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class DuplicateEntryError(Exception):
    """Egyediség vagy üzleti szabály sérül.
    Használd, ha a művelet ütközik a már meglévő adatokkal."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)


class FileError(Exception):
    """Általános fájlkezelési probléma.
    Akkor használd, ha hiba van, de nincs specifikusabb kivétel."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class FileFormatError(Exception):
    """A fájl tartalma nem felel meg az elvárt sémának vagy kódolásnak.
    Vesd be, ha a parser vagy dekóder elutasítja a fájlt."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class FileAccessError(Exception):
    """Jogosultság vagy útvonal akadályozza a fájl elérését.
    Használd, ha a fájl nem nyitható meg olvasásra/írásra."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class BusinessRuleError(Exception):
    """Üzleti szabály sérül a validáció után.
    Vesd be, ha a kérés szerkezetileg jó, de a domain szabályai tiltják."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
        

# WARNING: 
class ConnectionError(Exception):
    """A hálózat nem érhető el vagy a távoli szolgáltatás elutasította a kapcsolatot.
    Használd, ha a próbálkozások elfogytak és beavatkozás kell."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.warning(message)

class RateLimitError(Exception):
    """A külső API limitálta a kéréseket.
    Jelezd vele, hogy vissza kell venni vagy késleltetett újrapróbálkozás kell."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.warning(message)

class UnsafeOperationError(Exception):
    """Potenciálisan veszélyes művelet észlelve.
    Használd, ha a művelet biztonsági kockázatot jelenthet."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.warning(message)

# AUTH ERRORS
class AuthenticationError(Exception):
    """A felhasználó azonosítása nem sikerült.
    Használd, ha az ok nem tisztázható biztonságosan vagy érzékeny."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("AuthenticationError",message)
        raise HTTPException(status_code=401, detail="Authentication failed.")

class InvalidTokenError(Exception):
    """A token hibás, lejárt vagy visszavont.
    Vesd be, ha a token feldolgozása vagy ellenőrzése sikertelen."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("InvalidTokenError",message)
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    
class UserNotFoundError(Exception):
    """A felhasználói rekord nem található.
    Használd, ha a megadott azonosítók nem egyeznek ismert felhasználóval."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("UserNotFoundError",message)
        raise HTTPException(status_code=404, detail="User not found.")
        
class PermissionDeniedError(Exception):
    """A felhasználó be van jelentkezve, de nincs jogosultsága.
    Vesd be, ha ACL/RBAC szabály tiltja a műveletet."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("PermissionDeniedError",message)
        raise HTTPException(status_code=403, detail="Permission denied.")

class InvalidCredentialsError(Exception):
    """A megadott felhasználónév/jelszó páros hibás.
    Használd, ha konkrét hitelesítési adat ütközik, de nem akarsz részleteket kiadni."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("InvalidCredentialsError",message)
        raise HTTPException(status_code=401, detail="Invalid credentials.")

class SessionExpiredError(Exception):
    """A munkamenet létezik, de lejárt vagy kijelentkeztek.
    Ezzel jelezd, hogy újra kell autentikálni."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.auth("SessionExpiredError",message)
        raise HTTPException(status_code=440, detail="Session expired.")

class UserIsInactive(Exception):
    """
    """
    def __inti__(self,message:str) -> None:
        super().__init__(message)
        logger.auth("UserIsInactive",message)
        raise HTTPException(403,"Account is inactive")
    
class UserTOTPMismatch(Exception):
    """
    """
    def __init__(self,message:str) -> None:
        super().__init__(message)
        logger.auth("UserTOTPMismatch",message)
        raise HTTPException(401,"Invalid TOTP code")

class User2faDisable(Exception):
    def __init__(self, message:str) -> None:
        super().__init__(message)
        logger.auth("User2faDisable",message)
        raise HTTPException(409,"Two-factor authentication cannot be disabled")

class User2faTypeError(Exception):
    def __init__(self, message:str) -> None:
        super().__init__(message)
        logger.auth("User2faTypeError",message)
        raise HTTPException(409,"Invalid two-factor authentication type")
class UserTotpFormatError(Exception):
    def __init__(self,message:str) -> None:
        super().__init__(message)
        logger.auth("UserTotpLenError",message)
        raise HTTPException(422, "TOTP code has an invalid format")
# MAIL ERRORS 

class MailError(Exception):
    """Általános levelezési probléma.
    Használd, ha a levélküldés nem sikerült, de nincs specifikusabb kivétel."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailConfigurationError(Exception):
    """Hibás vagy hiányzó levelezési konfiguráció.
    Vesd be, ha a környezeti változók vagy beállítások nem megfelelőek."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailSendError(Exception):
    """A levélküldés sikertelen.
    Használd, ha a SMTP szerver vagy API nem fogadta el a levelet."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailTemplateError(Exception):
    """A levélsablon feldolgozása sikertelen.
    Vesd be, ha a sablon hiányzik vagy hibásan van formázva."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class MailConnectionError(Exception):
    """Nem sikerült kapcsolódni a levelező szerverhez.
    Használd, ha hálózati probléma vagy szerver elérhetetlenség miatt nem jött létre kapcsolat."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailAuthenticationError(Exception):
    """A levelező szerverre történő hitelesítés sikertelen.
    Vesd be, ha a megadott felhasználónév/jelszó páros hibás vagy a szerver elutasította."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailRecipientError(Exception):
    """A címzett e-mail címe érvénytelen vagy elutasított.
    Használd, ha a címzett formátuma hibás vagy a szerver nem fogadja el."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)
class MailTimeoutError(Exception):
    """A levelező művelet időtúllépés miatt megszakadt.
    Használd, ha a szerver nem válaszolt a megadott időn belül."""
    def __init__(self, message: str) -> None:
        super().__init__(message)
        logger.error(message)

class TelegramError(Exception):
    """
    A telegram olyan hibá ütközik amikor nincs pontosa definálva.
    """
    def __init__(self, message:str) -> None:
        super().__init__(message)
        logger.error(message)
