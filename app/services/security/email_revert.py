"""E-mail-csere visszavonása a régi címre küldött linkkel (audit terv 7.1).

A visszavonás visszaírja a régi címet, kiléptet mindenhonnan, és a fiókot addig zárolja, amíg a tulajdonos
új jelszót nem állít be: a csere idején a régi jelszó más kezében is lehetett.
"""
import asyncio
import datetime
import hashlib
import secrets
from uuid import UUID

from sqlalchemy.orm import Session

from conf.notifiers.structures.auth.email_changed import EmailChangedNotifier
from core import config
from db.session import SessionLocal
from models import user_model
from models.auth import email_change_reverts_model
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.auth.token.session_revocation import revoke_user_sessions
from services.notifiers.Mail.send import MailSend

Revert = email_change_reverts_model.EmailChangeRevert
TTL = datetime.timedelta(days=7)


class RevertError(Exception):
    """A felhasználónak megjeleníthető hiba."""


INVALID = "A visszavonó link érvénytelen, lejárt, vagy már fel lett használva."
TAKEN = "A régi e-mail-cím időközben foglalt lett. Fordulj az üzemeltetőhöz."


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime.datetime:
    return datetime.datetime.now(config.Timezone_OBJ)


def create(db: Session, user_id: UUID, old_email: str) -> str:
    """A hívó tranzakciójában veszi fel a visszavonó tokent; a nyers token csak a levélbe kerül."""
    token = secrets.token_urlsafe(32)
    db.add(Revert(user_id=user_id, token_hash=_hash(token), old_email=old_email, expires_at=_now() + TTL))
    return token


def send_link(ip: str, user_id: UUID, old_email: str, token: str) -> None:
    url = f"https://{config.DOMAIN}/oauth/revert-email?token={token}"
    message = EmailChangedNotifier(receiver_user_id=user_id, url=url)
    asyncio.run(MailSend(message_obj=message, addresses=[old_email])())


def holder(db: Session, email: str) -> UUID | None:
    """Akinek egy még visszavonható cseréje volt ez a régi címe; addig más fiók nem foglalhatja el."""
    row = db.query(Revert.user_id).filter(
        Revert.old_email == email, Revert.used_at.is_(None), Revert.expires_at > _now()).first()
    return row[0] if row else None


def _open(db: Session, token: str) -> "email_change_reverts_model.EmailChangeRevert":
    row = db.query(Revert).filter(
        Revert.token_hash == _hash(token), Revert.used_at.is_(None), Revert.expires_at > _now()).first()
    if row is None:
        raise RevertError(INVALID)
    return row


def check(token: str) -> None:
    with SessionLocal() as db:
        _open(db, token)


def revert(ip: str, token: str) -> str:
    """Visszaírja a régi címet; a visszaadott cím a jelszó-visszaállító levélhez kell."""
    with SessionLocal() as db:
        row = _open(db, token)
        row_id, user_id, old_email = row.id, row.user_id, row.old_email
        claimed = db.query(Revert).filter(Revert.id == row_id, Revert.used_at.is_(None)).update(
            {Revert.used_at: _now()}, synchronize_session=False)
        user = db.query(user_model.User).filter(user_model.User.id == user_id).first()
        if claimed != 1 or user is None:
            raise RevertError(INVALID)
        if db.query(user_model.User.id).filter(user_model.User.email == old_email,
                                               user_model.User.id != user_id).first() is not None:
            raise RevertError(TAKEN)
        # a későbbi cserék linkjei ennél újabb (idegen) címre vinnék vissza a fiókot
        # (uuid7 azonosító: időrendben nő)
        db.query(Revert).filter(Revert.user_id == user_id, Revert.id > row_id).delete(synchronize_session=False)
        user.email = old_email
        user.owner_confirmation_required_at = _now()
        user.admin_email_changed_at = None
        audit.record_defensive(db, AuditAction.ACCOUNT_EMAIL_CHANGED, actor=user_id, target=user_id,
                               details={"method": "revert"})
        db.commit()
    revoke_user_sessions(ip, user_id)
    return old_email
