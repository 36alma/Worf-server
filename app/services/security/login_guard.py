"""Amit a belépési szolgáltatások (jelszó és 2FA, REST és OAuth) hívnak."""
import asyncio
import threading
from uuid import UUID

from conf.notifiers.structures.auth.account_locked import AccountLockedNotifier
from core import logger
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.notifiers.Main.notifiers import Notifiers
from services.security import ip_ban, protection


def _send(ip: str, user_id: UUID, minutes: int) -> None:
    try:
        message = AccountLockedNotifier(receiver_user_id=user_id, minutes=minutes)
        asyncio.run(Notifiers(ip=ip, types=["mail", "push"], message_obj=message)())
    except Exception as exc:  # noqa: BLE001 - az értesítés hibája nem befolyásolhatja a belépést
        logger.error(ip, {"event": "LockNotifyFailed", "error_type": type(exc).__name__},
                     "A zárolásról szóló értesítés nem küldhető el.")


def failed(ip: str, email: str, user_id: UUID | None) -> None:
    """Hibás jelszó, kód vagy ismeretlen fiók. A levél háttérszálon megy, hogy a válaszidő ne áruljon el semmit."""
    seconds = protection.register_failure(ip, email)
    ip_ban.register_failed_account(ip, email)
    if seconds and user_id is not None:
        audit.record_done(AuditAction.ACCOUNT_LOCKED, actor_type="system", target=user_id,
                          details={"method": "auto"})
        if protection.claim_notification(user_id):
            threading.Thread(target=_send, args=(ip, user_id, seconds // 60), daemon=True).start()
