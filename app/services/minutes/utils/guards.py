import datetime
from uuid import UUID

from sqlalchemy.orm import Session as OrmSession

from core import RecordNotFoundError, ValidationError
from models import meeting_agenda_item_model, meeting_minutes_model
from services.minutes.utils.error_codes import MinutesErrorCode


def get_live_minutes(
    session: OrmSession, ip: str, minutes_id: UUID,
) -> meeting_minutes_model.MeetingMinutes:
    """Betölti a jegyzőkönyvet; a kukába tett (soft delete) sor "nem létezik"-nek számít.

    Ugyanabban a tranzakcióban hívandó, mint amiben a hívó a módosítást végzi -
    így a betöltött sor rögtön módosítható.
    """
    db_minutes = session.query(meeting_minutes_model.MeetingMinutes).filter(
        meeting_minutes_model.MeetingMinutes.id == minutes_id,
        meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
    ).first()
    if db_minutes is None:
        raise RecordNotFoundError(
            ip=ip, message="A jegyzőkönyv nem található.", extra={"minutes_id": str(minutes_id)})
    return db_minutes


def ensure_minutes_not_archived(ip: str, minutes_id: UUID, archived_at: datetime.datetime | None) -> None:
    """Az archivált jegyzőkönyv írásvédett, amíg az archiválást vissza nem vonják."""
    if archived_at is not None:
        raise ValidationError(
            ip=ip,
            message=(
                "Az archivált jegyzőkönyv nem módosítható; "
                "előbb vond vissza az archiválást."
            ),
            extra={"minutes_id": str(minutes_id)},
            client_message=MinutesErrorCode.ARCHIVED_READ_ONLY,
        )


def ensure_minutes_is_draft(
    session: OrmSession, ip: str, minutes_id: UUID,
) -> meeting_minutes_model.MeetingMinutes:
    """Betölti a jegyzőkönyvet, és ellenőrzi, hogy DRAFT állapotban van-e (és nem archivált).

    Ugyanabban a tranzakcióban hívandó, mint amiben a hívó a módosítást végzi -
    így a betöltött sor rögtön módosítható.
    """
    db_minutes = get_live_minutes(session, ip, minutes_id)
    if db_minutes.status != meeting_minutes_model.MeetingMinutesStatus.DRAFT:
        raise ValidationError(
            ip=ip,
            message=(
                "A jegyzőkönyv csak piszkozat (DRAFT) "
                f"állapotban módosítható, jelenlegi állapot: '{db_minutes.status.value}'."
            ),
            extra={"minutes_id": str(minutes_id)},
        )
    ensure_minutes_not_archived(ip, minutes_id, db_minutes.archived_at)
    return db_minutes


def ensure_agenda_item_minutes_is_draft(
    session: OrmSession, ip: str, agenda_item_id: UUID,
) -> tuple[meeting_agenda_item_model.MeetingAgendaItem, meeting_minutes_model.MeetingMinutes]:
    """Betölti a napirendi pontot a szülő jegyzőkönyvvel együtt, és ellenőrzi,
    hogy a szülő DRAFT állapotban van-e."""
    db_agenda_item = session.query(meeting_agenda_item_model.MeetingAgendaItem).filter(
        meeting_agenda_item_model.MeetingAgendaItem.id == agenda_item_id,
    ).first()
    if db_agenda_item is None:
        raise RecordNotFoundError(
            ip=ip, message="A napirendi pont nem található.", extra={"agenda_item_id": str(agenda_item_id)})
    db_minutes = ensure_minutes_is_draft(session, ip, db_agenda_item.minutes_id)
    return db_agenda_item, db_minutes
