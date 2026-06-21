from uuid import UUID

from core import DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import group_calendar_event_model
from sqlalchemy.exc import SQLAlchemyError


class DeleteGroupCalendarEvent:
    """
    Egyetlen csoportnaptár-esemény törlése azonosító alapján.

    Args:
        ip (str): A kérés indítójának IP címe naplózáshoz.
        group_calendar_event_id (UUID): A törlendő esemény egyedi azonosítója.

    Returns:
        bool: `True`, ha a rekord létezett és sikeresen törlődött.

    Raises:
        RecordNotFoundError: Ha nincs ilyen esemény.
        DatabaseError: Váratlan adatbázishiba törlés közben.
    """

    def __new__(cls, ip: str, group_calendar_event_id: UUID) -> bool:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar_event = (
                        Session.query(group_calendar_event_model.GroupCalendarEvent)
                        .filter(
                            group_calendar_event_model.GroupCalendarEvent.id
                            == group_calendar_event_id
                        )
                        .first()
                    )
                    if db_group_calendar_event:
                        Session.delete(db_group_calendar_event)
                        logger.info(
                            ip=ip,
                            e=(
                                "Naptáresemény törölve: "
                                f"{db_group_calendar_event.name} "
                                f"(ID:{db_group_calendar_event.id}, "
                                f"CALENDAR:{db_group_calendar_event.calendar_id})"
                            ),
                        )
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                                "Naptáresemény nem található a megadott azonosítóval."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Váratlan adatbázishiba a naptáresemény törlésekor: {exc}"
                    ),
                )
