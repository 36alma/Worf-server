from uuid import UUID

from core import logger
from models import meeting_minutes_history_model, meeting_minutes_model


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
        ip=ip,
        types=types,
        e=(
            f"(MINUTES_ID:{minutes_id} GROUP_ID:{group_id} USER_ID:{actor_user_id or '-'}) "
            f"subject={subject!r} status={status}{detail}"
        ),
    )
