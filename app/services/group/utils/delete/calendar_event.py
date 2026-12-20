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
                        logger.info(ip, {"group_calendar_event_name": str(db_group_calendar_event.name), "group_calendar_event_id": str(db_group_calendar_event.id), "calendar_id": str(db_group_calendar_event.calendar_id)}, "Naptáresemény törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Naptáresemény nem található a megadott azonosítóval.",
                            extra={"group_calendar_event_id": str(group_calendar_event_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a naptáresemény törlésekor.",
                    extra={"error_type": type(exc).__name__, "group_calendar_event_id": str(group_calendar_event_id), "error_message": str(exc)},
                )
