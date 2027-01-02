"""A fiók biztonsági változásairól szóló értesítések (audit terv 7.1).

A küldés mindig a tranzakció véglegesítése után, háttérszálon fut; a hibája nem akasztja meg a műveletet.
A push sablon csak annyit mond, hogy történt valami (név, IP, eszköz nélkül); a részlet a levélben van.
"""
import asyncio
import threading
from typing import Callable
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.orm import Session

from conf.notifiers.structures.auth.security_notice import SecurityNoticeNotifier
from core import config, logger
from models import user_model
from services.audit import context as audit_context
from services.notifiers.Main.notifiers import Notifiers
from services.security import email_revert

PASSWORD_CHANGED = "A fiókod jelszava megváltozott."
MFA_CHANGED = "A fiókod kétfaktoros hitelesítésének beállítása megváltozott."
NEW_APPLICATION = ("Egy új alkalmazás kapott hozzáférést a fiókodhoz. "
                   "A kapcsolt alkalmazások listájában tudod visszavonni.")


def _background(ip: str, job: Callable[[], None]) -> None:
    def run() -> None:
        try:
            job()
        except Exception as exc:  # noqa: BLE001 - az értesítés hibája nem akadályozhatja a műveletet
            logger.error(ip, {"event": "AccountNoticeFailed", "error_type": type(exc).__name__},
                         "A biztonsági értesítés nem küldhető el.")

    threading.Thread(target=run, daemon=True).start()


def send(ip: str, user_id: UUID, text: str) -> None:
    def job() -> None:
        channels = ["mail", "push"] if config.MAIL_ENABLED is True else ["push"]
        message = SecurityNoticeNotifier(receiver_user_id=user_id, message=text)
        asyncio.run(Notifiers(ip=ip, types=channels, message_obj=message)())

    _background(ip, job)


def on_commit(db: Session, job: Callable[[], None]) -> None:
    def run(_session: Session) -> None:
        job()

    event.listen(db, "after_commit", run, once=True)


def _by_owner(user_id: UUID) -> bool:
    """Admin módosításról az admin ág külön, saját szöveggel értesít."""
    current = audit_context.current()
    return current is None or current.actor_id is None or current.actor_id == user_id


def credential_changes(db: Session, ip: str, user: user_model.User, changed: set[str],
                       old_email: str | None = None) -> None:
    """A módosítás tranzakciójában hívandó; a levelek a commit után mennek ki."""
    user_id = user.id
    if "email" in changed and old_email and config.MAIL_ENABLED is True:
        # a régi címre akkor is megy, ha admin módosított
        token = email_revert.create(db, user_id, old_email)
        on_commit(db, lambda: _background(ip, lambda: email_revert.send_link(ip, user_id, old_email, token)))
    if not _by_owner(user_id):
        return
    if "password" in changed:
        on_commit(db, lambda: send(ip, user_id, PASSWORD_CHANGED))
    # a 2FA titok előkészítése még nem változás, amíg a 2FA nincs bekapcsolva
    if "is_2fa_enable" in changed or (changed & {"totp_type", "totp_secret"} and user.is_2fa_enable):
        on_commit(db, lambda: send(ip, user_id, MFA_CHANGED))
