"""A saját jelszó, e-mail-cím és 2FA módosításának szabályai.

- Mindháromhoz a jelenlegi jelszó kell: egy ellopott vagy külső alkalmazásnak adott access token
  önmagában kevés.
- Bekapcsolt 2FA mellett a 2FA és az e-mail-cím módosításához a mostani faktor kódja is kell
  (az e-mail-cím átírása a kódok és a jelszó-visszaállítás célpontját is átvinné).
- Az új faktor csak egy vele előállított kóddal igazolva lép életbe. Addig a beállítás Redisben vár,
  az adatbázisban a régi állapot marad, így a felhasználó nem tudja kizárni magát.
"""
import json
from typing import cast
from uuid import UUID

import pyotp

from core import PermissionDeniedError, ValidationError, config
from db.session import SessionLocal
from models import user_model
from models.user.user_model import Totp_Type
from services.auth.MFA import backup_codes
from services.auth.MFA.utils import email_code
from services.auth.MFA.utils.limits import check_mfa_attempt, check_mfa_send
from services.auth.MFA.utils.totp_cover import TOTP_Cover
from services.security import protection, sessions
from services.security.admin import mark_totp_used, require_fresh_totp
from services.user.utils.modify.user import ModifyUser

DISABLE = "off"
_SETUP_TTL_SECONDS = 600
_NO_PENDING = "Nincs folyamatban lévő 2FA-beállítás, vagy lejárt. Kezdd újra."


def _key(user_id: UUID) -> str:
    return f"mfa:setup:{user_id}"


def _deny(ip: str, message: str, user_id: UUID) -> None:
    raise PermissionDeniedError(ip=ip, message=message, client_message=message, extra={"user_id": str(user_id)})


def _invalid(ip: str, message: str, user_id: UUID) -> None:
    raise ValidationError(ip=ip, message=message, client_message=message, extra={"user_id": str(user_id)})


def active_method(user_id: UUID) -> Totp_Type | None:
    """A ténylegesen érvényben lévő második faktor."""
    User = user_model.User
    with SessionLocal() as db:
        row = db.query(User.is_2fa_enable, User.totp_type).filter(User.id == user_id).first()
    return row.totp_type if row is not None and row.is_2fa_enable else None


def changes_email(user_id: UUID, email: str | None) -> bool:
    if email is None:
        return False
    with SessionLocal() as db:
        current = db.query(user_model.User.email).filter(user_model.User.id == user_id).scalar()
    return bool(current != email)


def requested_change(ip: str, user_id: UUID, is_2fa_enable: bool | None, totp_type: str | None) -> str | None:
    """None: nincs 2FA-változás; `DISABLE`: kikapcsolás; "totp"/"email": új faktor beállítása.

    A jelenlegi állapottal egyező érték nem változás: a profil teljes visszaküldése nem kér jelszót.
    """
    active = active_method(user_id)
    if is_2fa_enable is False:
        return DISABLE if active is not None else None
    if totp_type is None:
        if is_2fa_enable and active is None:
            _invalid(ip, "A 2FA bekapcsolásához add meg a típusát (totp_type).", user_id)
        return None
    return None if active is not None and totp_type == active.value.lower() else totp_type


def require_password(ip: str, user_id: UUID, password: str | None) -> None:
    if not password:
        _deny(ip, "Ehhez a módosításhoz add meg a jelenlegi jelszavadat (current_password).", user_id)
    sessions.require_password(ip, user_id, cast(str, password))


def require_current_factor(ip: str, user_id: UUID, code: str | None) -> None:
    """Bekapcsolt 2FA mellett a mostani faktor kódja (TOTP, tartalék kód vagy emailes kód)."""
    method = active_method(user_id)
    if method is None:
        return
    value = (code or "").strip()
    if not value:
        _deny(ip, "Ehhez a módosításhoz add meg a mostani kétlépcsős kódodat (code).", user_id)
    if method == Totp_Type.TOTP and backup_codes.normalize(value) is None:
        require_fresh_totp(ip, user_id, value)
        return
    check_mfa_attempt(ip, user_id)
    valid = (email_code.consume(user_id, value) if method == Totp_Type.EMAIL
             else backup_codes.consume(ip, user_id, value))
    if not valid:
        _deny(ip, "Hibás hitelesítő kód.", user_id)


def send_current_code(ip: str, user_id: UUID, password: str) -> None:
    """Emailes 2FA-nál a módosításhoz szükséges kód kiküldése."""
    require_password(ip, user_id, password)
    if active_method(user_id) != Totp_Type.EMAIL:
        _invalid(ip, "A fiókon nincs emailes kétlépcsős azonosítás.", user_id)
    email_code.issue_and_send(ip, user_id)


def _totp_details(user_id: UUID, secret: str) -> dict[str, str]:
    with SessionLocal() as db:
        email = db.query(user_model.User.email).filter(user_model.User.id == user_id).scalar()
    uri = pyotp.TOTP(secret).provisioning_uri(name=str(email), issuer_name=config.APP_NAME)
    return {"secret": secret, "uri": uri}


def pending_setup(user_id: UUID) -> dict[str, str] | None:
    """A megerősítésre váró beállítás, hibás kód után az oldal újrarajzolásához."""
    raw = protection.client().get(_key(user_id))
    if raw is None:
        return None
    pending: dict[str, str] = json.loads(cast(str, raw))
    if pending["method"] != "totp":
        return {"confirmation_required": pending["method"]}
    return {"confirmation_required": "totp", **_totp_details(user_id, TOTP_Cover().decode(pending["secret"]))}


def require_mail(ip: str, user_id: UUID, method: str | None) -> None:
    """Emailes faktor csak bekapcsolt levélküldéssel állítható be."""
    if method == "email" and config.MAIL_ENABLED is not True:
        _invalid(ip, "A levélküldés ki van kapcsolva, emailes 2FA nem állítható be.", user_id)


def reserve_send(ip: str, user_id: UUID, method: str | None) -> None:
    """Emailes faktornál hely a kiküldési keretben; ha betelt, 429."""
    if method == "email":
        check_mfa_send(ip, user_id)


def start(ip: str, user_id: UUID, method: str) -> dict[str, str]:
    """Új faktor előkészítése; a fiók a megerősítésig nem változik."""
    require_mail(ip, user_id, method)
    reserve_send(ip, user_id, method)
    return prepare(ip, user_id, method)


def prepare(ip: str, user_id: UUID, method: str) -> dict[str, str]:
    """A `start` második fele, ha a hívó az ellenőrzéseket (`require_mail`, `reserve_send`) a saját
    írásai előtt már elvégezte."""
    result = {"confirmation_required": method}
    pending = {"method": method}
    if method == "totp":
        secret = pyotp.random_base32()
        pending["secret"] = TOTP_Cover().encode(secret)
        result.update(_totp_details(user_id, secret))
    protection.client().set(_key(user_id), json.dumps(pending), ex=_SETUP_TTL_SECONDS)
    if method == "email":
        email_code.send_new(ip, user_id)
    return result


def confirm(ip: str, user_id: UUID, code: str) -> None:
    """Az előkészített faktor élesítése a vele előállított kóddal."""
    raw = protection.client().get(_key(user_id))
    if raw is None:
        _invalid(ip, _NO_PENDING, user_id)
    pending: dict[str, str] = json.loads(cast(str, raw))
    check_mfa_attempt(ip, user_id)
    value = code.strip().replace(" ", "")
    if pending["method"] == "totp":
        valid = pyotp.TOTP(TOTP_Cover().decode(pending["secret"])).verify(value)
    else:
        valid = email_code.consume(user_id, value)
    if not valid:
        _deny(ip, "Hibás hitelesítő kód.", user_id)
    if pending["method"] == "totp":
        mark_totp_used(ip, user_id, value)  # ugyanez a kód ne kapcsolhasson ki vagy át semmit
    ModifyUser(ip=ip, user_id=user_id, is_2fa_enable=True, totp_type=pending["method"],
               totp_secret=pending.get("secret"))
    protection.client().delete(_key(user_id))


def disable(ip: str, user_id: UUID) -> str:
    return str(ModifyUser(ip=ip, user_id=user_id, is_2fa_enable=False, totp_type=None, totp_secret=None))
