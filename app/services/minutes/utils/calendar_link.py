from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import group_calendar_event_model, group_calendar_model


def EnsureCalendarEventInGroup(ip: str, event_id: UUID, group_id: UUID) -> None:
    """A jegyzőkönyvhöz csak a saját csoportjának naptáreseménye köthető, és csak annak
    meghívottjai/jelenléte kérdezhető le - különben egy másik csoport eseményének
    résztvevői kiszivároghatnának."""
    try:
        with SessionLocal() as Session:
            db_event_id = (
                Session.query(group_calendar_event_model.GroupCalendarEvent.id)
                .join(
                    group_calendar_model.GroupCalendar,
                    group_calendar_model.GroupCalendar.id
                    == group_calendar_event_model.GroupCalendarEvent.calendar_id,
                )
                .filter(
                    group_calendar_event_model.GroupCalendarEvent.id == event_id,
                    group_calendar_model.GroupCalendar.group_id == group_id,
                )
                .first()
            )
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip,
            message="Hiba a naptáresemény ellenőrzésekor.",
            extra={"error_type": type(exc).__name__, "group_id": str(group_id), "event_id": str(event_id), "error_message": str(exc)},
        )
    if db_event_id is None:
        raise RecordNotFoundError(
            ip=ip,
            message="A naptáresemény nem található ebben a csoportban.",
            extra={"group_id": str(group_id), "event_id": str(event_id)},
        )

