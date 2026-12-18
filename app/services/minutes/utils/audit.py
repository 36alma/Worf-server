from uuid import UUID

from core import DataEncryption, logger
from models import meeting_minutes_history_model, meeting_minutes_model


_cipher: DataEncryption | None = None


def _encrypted(value: object) -> str:
    """Személyes azonosító titkosítva a logba; hiba esetén `[REDACTED]`, sosem a nyers érték."""
    global _cipher
    try:
        if _cipher is None:
            _cipher = DataEncryption()
        return _cipher.encrypt(str(value))
    except Exception:
        return "[REDACTED]"


def MinutesHistoryRow(
    db_minutes: meeting_minutes_model.MeetingMinutes,
    action_type: meeting_minutes_history_model.MeetingMinutesHistoryActionType,
    actor_user_id: UUID | None,
    old_value: str | None = None,
    new_value: str | None = None,
) -> meeting_minutes_history_model.MeetingMinutesHistory:
    """Audit-sor a jegyzőkönyv history táblájába (a hívó tranzakciójában adandó hozzá)."""
    return meeting_minutes_history_model.MeetingMinutesHistory(
        minutes_id=db_minutes.id,
        group_id=db_minutes.group_id,
        user_id=actor_user_id,
        action_type=action_type,
        old_value=old_value,
        new_value=new_value,
    )


def LogMinutesAudit(
    ip: str | bool,
    types: str,
    minutes_id: UUID,
    group_id: UUID,
    actor_user_id: UUID | None,
    subject: str,
    status: str,
    detail: str = "",
) -> None:
    """Sor a `/var/log/worf/minutes.log` fájlba.

    A tranzakció COMMIT-ja UTÁN hívandó, hogy csak ténylegesen megtörtént művelet kerüljön a naplóba.
    A tárgyat `!r`-rel írjuk ki, így egy sortöréses tárgy sem hamisíthat naplósort.
    """
    logger.minutes(
        ip,
        {
            "types": types,
            "minutes_id": str(minutes_id),
            "group_id": str(group_id),
            "actor_user_id": _encrypted(actor_user_id) if actor_user_id else "-",
        },
        f"subject={subject!r} status={status}{detail}",
    )
