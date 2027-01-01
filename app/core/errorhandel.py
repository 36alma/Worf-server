from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

from .logger import logger

# ERROR HANDLING CLASSES


class AppError(Exception):
    """Általános alkalmazáshiba.
    Akkor vesd be, ha egyik specifikusabb kivétel sem illik a helyzetre."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Application error occurred.") -> None:
        super().__init__(message)
        logger.error(ip=ip,extra=extra,msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class ConfigError(Exception):
    """Konfigurációs vagy környezeti probléma.
    Használd, ha kötelező beállítás hiányzik, hibás vagy nem érhető el."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Configuration error.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class ValidationError(Exception):
    """A bemenet nem felel meg a validációs szabályoknak.
    Ezzel állítsd le a feldolgozást még mielőtt downstream rendszerekhez érne."""

    def __init__(
        self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 422,
        client_message: str | dict[str, Any] = "Validation failed.",
    ) -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class DatabaseError(Exception):
    """Váratlan adatbázishiba.
    Akkor használd, ha a driver hibát ad, de nem rekordhoz köthető."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Database error.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class DatabaseRecordError(Exception):
    """Rekord mentése vagy frissítése közben fellépő hiba.
    Vesd be, ha a művelet ütközik integritási szabályokkal vagy tranzakciós
    problémával, és a rekord nem menthető."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Unable to save the record. Please try again later.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(
            status_code=client_code,
            detail=client_message)


class RecordNotFoundError(Exception):
    """A keresett rekord nem létezik.
    Vesd be, ha a lekérdezés nem talál adatot és ez kivételes helyzet."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 404, client_message: str = "Record not found.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class DuplicateEntryError(Exception):
    """Egyediség vagy üzleti szabály sérül.
    Használd, ha a művelet ütközik a már meglévő adatokkal."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Duplicate entry.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class FileError(Exception):
    """Általános fájlkezelési probléma.
    Akkor használd, ha hiba van, de nincs specifikusabb kivétel."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "File error.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class FileFormatError(Exception):
    """A fájl tartalma nem felel meg az elvárt sémának vagy kódolásnak.
    Vesd be, ha a parser vagy dekóder elutasítja a fájlt."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 422, client_message: str = "Invalid file format.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class FileAccessError(Exception):
    """Jogosultság vagy útvonal akadályozza a fájl elérését.
    Használd, ha a fájl nem nyitható meg olvasásra/írásra."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 403, client_message: str = "File access denied.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class BusinessRuleError(Exception):
    """Üzleti szabály sérül a validáció után.
    Vesd be, ha a kérés szerkezetileg jó, de a domain szabályai tiltják."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Business rule violation.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MissingPrerequisites(Exception):
    """Hiányzó előfeltételek / függőségek miatt a művelet nem futtatható.
    Vesd be, ha a kérés vagy művelet logikailag értelmezhető,
    de nem áll rendelkezésre a szükséges környezet, erőforrás,
    konfiguráció vagy projektstruktúra a végrehajtáshoz."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 412, client_message: str = "Missing prerequisites for operation.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)

# WARNING:


class ConnectionError(Exception):
    """A hálózat nem érhető el vagy a távoli szolgáltatás elutasította a kapcsolatot.
    Használd, ha a próbálkozások elfogytak és beavatkozás kell."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 503, client_message: str = "Service unavailable due to connection error.") -> None:
        super().__init__(message)
        logger.warning(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class RateLimitError(Exception):
    """A külső API limitálta a kéréseket.
    Jelezd vele, hogy vissza kell venni vagy késleltetett újrapróbálkozás kell."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 429, client_message: str = "Rate limit exceeded.") -> None:
        super().__init__(message)
        logger.warning(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class UnsafeOperationError(Exception):
    """Potenciálisan veszélyes művelet észlelve.
    Használd, ha a művelet biztonsági kockázatot jelenthet."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 400, client_message: str = "Unsafe operation blocked.") -> None:
        super().__init__(message)
        logger.warning(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


# AUTH ERRORS
class AuthenticationError(Exception):
    """A felhasználó azonosítása nem sikerült.
    Használd, ha az ok nem tisztázható biztonságosan vagy érzékeny."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Authentication failed.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "AuthenticationError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class InvalidTokenError(Exception):
    """A token hibás, lejárt vagy visszavont.
    Vesd be, ha a token feldolgozása vagy ellenőrzése sikertelen."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Invalid or expired token.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InvalidTokenError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class TokenFraudError(Exception):
    """A token többszörös felhasználása vagy visszaélésszerű használata.
    Vesd be, ha ugyanazt a tokent többször próbálják felhasználni vagy csalás gyanúja merül fel."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Token reuse or fraud detected.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "TokenFraudError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)

class UserNotFoundError(Exception):
    """A felhasználói rekord nem található.
    Használd, ha a megadott azonosítók nem egyeznek ismert felhasználóval."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 404, client_message: str = "User not found.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "UserNotFoundError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


_denial_hook: Callable[[str, str | None], None] | None = None


def set_denial_hook(hook: Callable[[str, str | None], None]) -> None:
    """Az audit napló itt iratkozik fel a jogosultsági megtagadásokra (a core nem importálhatja a service réteget)."""
    global _denial_hook
    _denial_hook = hook


def _denied(kind: str, extra: dict[str, Any]) -> None:
    if _denial_hook is not None:
        permission = extra.get("permission")
        _denial_hook(kind, str(permission) if permission else None)


class PermissionDeniedError(Exception):
    """A felhasználó be van jelentkezve, de nincs jogosultsága.
    Vesd be, ha ACL/RBAC szabály tiltja a műveletet."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 403, client_message: str = "Permission denied.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "PermissionDeniedError"}, msg=message)
        _denied("missing_permission", extra)
        raise HTTPException(status_code=client_code, detail=client_message)


class InsufficientScopeError(Exception):
    """A felhasználó be van jelentkezve és a tokenje érvényes, de az OAuth access token
    `scope` claimje nem fedi le a kért jogosultságot. A `PermissionDeniedError`-tól eltérően
    ez kifejezetten OAuth 2.1 kliensekre vonatkozik (RFC 6750 §3.1) — natív, nem-OAuth
    tokennél ez a kivétel nem alkalmazandó, ott `PermissionDeniedError` a helyes."""

    def __init__(self, message: str, extra: dict[str, Any], permission: str, ip: str | bool = False, client_code: int = 403, client_message: str = "Insufficient scope.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InsufficientScopeError"}, msg=message)
        _denied("insufficient_scope", extra)
        raise HTTPException(
            status_code=client_code, detail=client_message,
            headers={
                "WWW-Authenticate": f'Bearer error="insufficient_scope", scope="{permission}"'})


class InvalidCredentialsError(Exception):
    """A megadott felhasználónév/jelszó páros hibás.
    Használd, ha konkrét hitelesítési adat ütközik, de nem akarsz részleteket kiadni."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Invalid credentials.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InvalidCredentialsError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class SessionExpiredError(Exception):
    """A munkamenet létezik, de lejárt vagy kijelentkeztek.
    Ezzel jelezd, hogy újra kell autentikálni."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 440, client_message: str = "Session expired.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "SessionExpiredError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class UserIsInactive(Exception):
    """A felhasználói fiók inaktív vagy tiltott."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 403, client_message: str = "Account is inactive") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "UserIsInactive"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class UserTOTPMismatch(Exception):
    """A megadott TOTP kód nem egyezik az elvárttal."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Invalid TOTP code") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "UserTOTPMismatch"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class User2faDisable(Exception):
    """A kétlépcsős azonosítás nem tiltható le."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Two-factor authentication cannot be disabled") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "User2faDisable"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class User2faTypeError(Exception):
    """Érvénytelen kétlépcsős azonosítási típus."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Invalid two-factor authentication type") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "User2faTypeError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class UserTotpFormatError(Exception):
    """A TOTP kód formátuma hibás."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 422, client_message: str = "TOTP code has an invalid format") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "UserTotpFormatError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class UserFeatureNotEnabledError(Exception):
    """
    A felhasznlónak nincs be kapcsolva a fukció
    """

    def __init__(self, message: str, extra: dict[str, Any], feature: str, ip: str | bool = False, client_code: int = 403, client_message: str | None = None) -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "UserFeatureNotEnabledError", "feature": feature}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message or f"Feature '{feature}' is not enabled")


# MAIL ERRORS
class MailError(Exception):
    """Általános levelezési probléma.
    Használd, ha a levélküldés nem sikerült, de nincs specifikusabb kivétel."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Mail error.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailConfigurationError(Exception):
    """Hibás vagy hiányzó levelezési konfiguráció.
    Vesd be, ha a környezeti változók vagy beállítások nem megfelelőek."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Mail configuration error.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailSendError(Exception):
    """A levélküldés sikertelen.
    Használd, ha a SMTP szerver vagy API nem fogadta el a levelet."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 502, client_message: str = "Mail send failed.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailTemplateError(Exception):
    """A levélsablon feldolgozása sikertelen.
    Vesd be, ha a sablon hiányzik vagy hibásan van formázva."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 500, client_message: str = "Mail template error.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailConnectionError(Exception):
    """Nem sikerült kapcsolódni a levelező szerverhez.
    Használd, ha hálózati probléma vagy szerver elérhetetlenség miatt nem jött létre kapcsolat."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 503, client_message: str = "Mail server unavailable.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailAuthenticationError(Exception):
    """A levelező szerverre történő hitelesítés sikertelen.
    Vesd be, ha a megadott felhasználónév/jelszó páros hibás vagy a szerver elutasította."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Mail authentication failed.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailRecipientError(Exception):
    """A címzett e-mail címe érvénytelen vagy elutasított.
    Használd, ha a címzett formátuma hibás vagy a szerver nem fogadja el."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 422, client_message: str = "Invalid mail recipient.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MailTimeoutError(Exception):
    """A levelező művelet időtúllépés miatt megszakadt.
    Használd, ha a szerver nem válaszolt a megadott időn belül."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 504, client_message: str = "Mail operation timed out.") -> None:
        super().__init__(message)
        logger.mail(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class TelegramError(Exception):
    """A Telegram olyan hibába ütközött, amelyre nincs külön kivétel."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 502, client_message: str = "Telegram service error.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class PushSendError(Exception):
    """
    Kivétel, amely akkor kerül dobásra,
    ha a push értesítés küldése közben hiba történik.
    """

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 502, client_message: str = "Push notification send failed.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class DeviceIsNotFound(Exception):
    """
    Az eszköz nem található.
    Vesd be, ha a lekérdezés nem talál adatot és ez kivételes helyzet.
    """

    def __init__(self, message: str, extra: dict[str, Any], type: str, ip: str | bool = False, client_code: int = 404, client_message: str = "Device not found.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": type}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class InvalidMultiFactorTypeError(Exception):
    """
    A megadott multi factor type nem érvényes.
    """

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 409, client_message: str = "Invalid multi-factor authentication type.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InvalidMultiFactorTypeError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class InvalidMultiFactorNumberError(Exception):
    """
    A megadott TOTP kód nem érvényes.
    """

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Invalid multi-factor verification code.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InvalidMultiFactorNumberError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class InvalidClientError(Exception):
    """
    Érvénytelen kliens hitelesítő adatok.

    Akkor dobjuk, ha a kliens autentikáció sikertelen (pl. ismeretlen client_id VAGY rossz client_secret).
    Biztonsági okból ugyanazt a választ adjuk mindkét esetre (ne lehessen client_id-t enumerálni).
    """

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 401, client_message: str = "Client authentication failed.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "InvalidClientError"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class GroupNotFound(Exception):
    """A kért csoport nem található.
    Vesd be, ha a megadott azonosítóval nincs elérhető csoport."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 404, client_message: str = "Group not found.") -> None:
        super().__init__(message)
        logger.auth(ip=ip, extra={**extra, "error_type": "GroupNotFound"}, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)

class MinutesExtractionError(Exception):
    """A feltöltött jegyzőkönyv-dokumentumból nem sikerült szöveget kinyerni.
    Vesd be, ha a fájltípus nem támogatott, vagy a kinyerés (docx/PDF/OCR) meghiúsul."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 422, client_message: str = "Document text extraction failed.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class MinutesAIStructuringError(Exception):
    """Az AI-alapú (Anthropic API) jegyzőkönyv-mezőkinyerés sikertelen.
    Vesd be, ha az API-hívás hibázik, vagy a válasz nem érvényesíthető a várt sémára."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False, client_code: int = 502, client_message: str = "AI-based field extraction failed.") -> None:
        super().__init__(message)
        logger.error(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)


class FeatureDisabledError(Exception):
    """A kért funkció jelenleg le van tiltva.
    Vesd be, ha egy funkció vagy szolgáltatás nem elérhető a konfiguráció miatt."""

    def __init__(self, message: str, extra: dict[str, Any], ip: str | bool = False,client_code: int = 503, client_message: str = "This feature is disabled.") -> None:
        super().__init__(message)
        logger.access(ip=ip, extra=extra, msg=message)
        raise HTTPException(status_code=client_code, detail=client_message)
