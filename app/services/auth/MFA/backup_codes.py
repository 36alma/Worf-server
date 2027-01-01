"""10 egyszer használható tartalék kód `XXXX-XXXXX-XXXXX` alakban: 4 karakter azonosító, 10 karakter titok."""
import asyncio
import datetime
import secrets
import threading
from uuid import UUID

from conf.notifiers.structures.auth.security_notice import SecurityNoticeNotifier
from core import config, logger, passwordmanger
from db.session import SessionLocal
from models.auth.totp_backup_codes_model import TotpBackupCode
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.notifiers.Main.notifiers import Notifiers

CODE_COUNT = 10
LOW_REMAINING = 2
# Crockford base32: nincs benne I, L, O, U, így kézzel beírva sem keverhető össze (32^10 = 50 bit titok).
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _random(length: int) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def normalize(code: str) -> str | None:
    """A beírt kód egységes alakja, vagy None, ha nem tartalék kód formátumú."""
    value = code.upper().replace("-", "").replace(" ", "").replace("O", "0").replace("I", "1").replace("L", "1")
    if len(value) != 14 or any(char not in _ALPHABET for char in value):
        return None
    return value


def generate(user_id: UUID) -> list[str]:
    """Új kódkészlet; a régi azonnal érvénytelen. A kódok csak itt, egyszer látszanak."""
    selectors: set[str] = set()
    while len(selectors) < CODE_COUNT:
        selectors.add(_random(4))
    codes: list[str] = []
    with SessionLocal() as db:
        db.query(TotpBackupCode).filter(TotpBackupCode.user_id == user_id).delete(synchronize_session=False)
        for selector in selectors:
            secret = _random(10)
            db.add(TotpBackupCode(user_id=user_id, selector=selector, code_hash=passwordmanger.Hasher(secret)))
            codes.append(f"{selector}-{secret[:5]}-{secret[5:]}")
        audit.record(db, AuditAction.ACCOUNT_BACKUP_CODES_GENERATED, actor=user_id, target=user_id)
        db.commit()
    return codes


def remaining(user_id: UUID) -> int:
    with SessionLocal() as db:
        return db.query(TotpBackupCode).filter(
            TotpBackupCode.user_id == user_id, TotpBackupCode.used_at.is_(None)).count()


def consume(ip: str, user_id: UUID, code: str) -> bool:
    """Igaz, ha a kód érvényes volt; ilyenkor azonnal felhasználtnak számít."""
    value = normalize(code)
    if value is None:
        return False
    with SessionLocal() as db:
        row = db.query(TotpBackupCode).filter(
            TotpBackupCode.user_id == user_id, TotpBackupCode.selector == value[:4],
            TotpBackupCode.used_at.is_(None)).first()
        if row is None or not passwordmanger.Check(row.code_hash, value[4:]):
            return False
        # atomi: két párhuzamos kérésből csak az egyik kap sort
        updated = db.query(TotpBackupCode).filter(
            TotpBackupCode.id == row.id, TotpBackupCode.used_at.is_(None)).update(
            {TotpBackupCode.used_at: datetime.datetime.now(config.Timezone_OBJ)}, synchronize_session=False)
        if updated != 1:
            return False
        audit.record(db, AuditAction.ACCOUNT_BACKUP_CODE_USED, actor=user_id, target=user_id)
        db.commit()
    _notify(ip, user_id, remaining(user_id))
    return True


def _notify(ip: str, user_id: UUID, left: int) -> None:
    text = f"Egy 2FA tartalék kóddal léptek be a fiókodba. Megmaradt kódok száma: {left}."
    if left <= LOW_REMAINING:
        text += " Hamarosan elfogynak: generálj új kódokat."

    def send() -> None:
        try:
            message = SecurityNoticeNotifier(receiver_user_id=user_id, message=text)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push"], message_obj=message)())
        except Exception as exc:  # noqa: BLE001 - az értesítés hibája nem akadályozza a belépést
            logger.error(ip, {"error_type": type(exc).__name__}, "A biztonsági értesítés nem küldhető el.")

    threading.Thread(target=send, daemon=True).start()
