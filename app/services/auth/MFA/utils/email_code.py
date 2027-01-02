"""Emailes 2FA kód kiadása és ellenőrzése (a natív API és az OAuth webes flow közös logikája)."""
import asyncio
import datetime
import hashlib
import hmac
import secrets
from uuid import UUID

from conf.notifiers.structures.auth.email_mfa import EmailMFA
from core import config
from db.session import SessionLocal
from models import multifactorauthentication_email_code_model
from services.auth.MFA.utils.limits import check_mfa_send
from services.notifiers import Notifiers

_Code = multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode
_CODE_TTL = datetime.timedelta(minutes=10)


def _hash(user_id: UUID, code: str) -> str:
    # Determinisztikus, kulcsolt hash: kereshető, de az adatbázisból nem fejthető vissza.
    message = f"email-mfa:{user_id}:{code}".encode()
    return hmac.new(config.DATA_ENCRYPTION_KEY.encode(), message, hashlib.sha256).hexdigest()


def issue_and_send(ip: str, user_id: UUID) -> None:
    """Új kódot ad ki (a korábbiakat érvényteleníti), és elküldi emailben."""
    check_mfa_send(ip, user_id)
    send_new(ip, user_id)


def send_new(ip: str, user_id: UUID) -> None:
    """Mint az `issue_and_send`, de a kiküldési keretet a hívó már ellenőrizte."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = datetime.datetime.now(config.Timezone_OBJ) + _CODE_TTL
    with SessionLocal() as session:
        session.query(_Code).filter(_Code.user_id == user_id, _Code.used.is_(False)).update(
            {_Code.used: True}, synchronize_session=False)
        session.add(_Code(user_id=user_id, code=_hash(user_id, code), expires_at=expires_at))
        session.commit()
    message = EmailMFA(receiver_user_id=user_id, email_code=code, expires_at=expires_at)
    asyncio.run(Notifiers(ip=ip, types=["mail"], message_obj=message)())


def consume(user_id: UUID, code: str) -> bool:
    """A kód egyszer használható: egyetlen UPDATE-tel ellenőrzi és jelöli felhasználtnak."""
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as session:
        updated = session.query(_Code).filter(
            _Code.user_id == user_id,
            _Code.code == _hash(user_id, code),
            _Code.used.is_(False),
            _Code.expires_at > now,
        ).update({_Code.used: True, _Code.used_at: now}, synchronize_session=False)
        session.commit()
    return updated == 1
