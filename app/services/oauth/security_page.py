"""A `/oauth/security` oldal logikája: saját 2FA kezelése a böngészőben.

Süti nincs: sikeres jelszó (és 2FA) után rövid életű munkamenet indul Redisben, az azonosítója rejtett
űrlapmezőben utazik. A módosítás szabályai ugyanazok, mint az API-n (services/auth/MFA/self_service):
minden változtatás a jelenlegi jelszót, bekapcsolt 2FA mellett a mostani kódot is kéri.
"""
from typing import Any
from uuid import UUID

from core import ValidationError
from db.session import SessionLocal
from models import user_model
from services.audit import context as audit_context
from services.auth.MFA import backup_codes, self_service
from services.auth.MFA.utils import email_code
from services.oauth import store
from services.security import protection
from services.security.admin import require_fresh_totp

BACKUP_CODES = "backup-codes"
_ACTIONS = (self_service.DISABLE, "totp", "email")


def open_session(user_id: UUID, mfa_type: str | None) -> str:
    """`mfa_type` megadva: a munkamenet a második faktor ellenőrzéséig zárt."""
    return store.create_security_session(
        {"user_id": str(user_id), "status": "mfa" if mfa_type else "ready", "mfa_type": mfa_type})


def load(session_id: str, status: str) -> dict[str, Any] | None:
    """Az adott állapotú, még használható munkamenet; a fiók azóta se legyen letiltva vagy zárolva."""
    data = store.get_security_session(session_id)
    if data is None or data.get("status") != status:
        return None
    user_id = UUID(str(data["user_id"]))
    User = user_model.User
    with SessionLocal() as db:
        row = db.query(User.is_active, User.owner_confirmation_required_at).filter(User.id == user_id).first()
    if row is None or not row.is_active or row.owner_confirmation_required_at is not None \
            or protection.admin_locked(user_id):
        store.delete_security_session(session_id)
        return None
    audit_context.set_actor(user_id)
    store.save_security_session(session_id, data)  # a lejárat a használattal megújul
    return data


def mark_ready(session_id: str, data: dict[str, Any]) -> None:
    data["status"] = "ready"
    store.save_security_session(session_id, data)


def overview(user_id: UUID) -> tuple[str, int]:
    """A fiók 2FA módja ("" ha nincs) és a felhasználatlan tartalék kódok száma."""
    active = self_service.active_method(user_id)
    method = active.value.lower() if active is not None else ""
    return method, backup_codes.remaining(user_id) if method == "totp" else 0


def _invalid(ip: str, message: str, user_id: UUID) -> None:
    raise ValidationError(ip=ip, message=message, client_message=message, extra={"user_id": str(user_id)})


def change(ip: str, user_id: UUID, action: str, password: str, code: str) -> dict[str, Any]:
    """Visszatérés: `{}` (kikapcsolva), új tartalék kódok, vagy a megerősítésre váró beállítás."""
    current = overview(user_id)[0]
    if action == BACKUP_CODES:
        if current != "totp":
            _invalid(ip, "Tartalék kód csak hitelesítő appos 2FA mellett kérhető.", user_id)
        self_service.require_password(ip, user_id, password)
        require_fresh_totp(ip, user_id, code.strip().replace(" ", ""))
        return {"codes": backup_codes.generate(user_id)}
    unchanged = action == current or (action == self_service.DISABLE and not current)
    if action not in _ACTIONS or unchanged:
        _invalid(ip, "Ez a módosítás most nem végezhető el.", user_id)
    self_service.require_password(ip, user_id, password)
    self_service.require_current_factor(ip, user_id, code)
    if action == self_service.DISABLE:
        self_service.disable(ip, user_id)
        return {}
    return self_service.start(ip, user_id, action)


def confirm(ip: str, user_id: UUID, code: str) -> list[str]:
    """Élesíti az új faktort; hitelesítő appnál a friss tartalék kódokkal tér vissza."""
    self_service.confirm(ip, user_id, code)
    return backup_codes.generate(user_id) if overview(user_id)[0] == "totp" else []


def send_code(ip: str, user_id: UUID) -> None:
    """Emailes 2FA-nál a módosításhoz szükséges kód (a munkamenet jelszóval már igazolt)."""
    if overview(user_id)[0] != "email":
        _invalid(ip, "A fiókon nincs emailes kétlépcsős azonosítás.", user_id)
    email_code.issue_and_send(ip, user_id)
