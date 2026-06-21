from uuid import UUID

from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from models import group_calendar_event_model
from sqlalchemy.exc import SQLAlchemyError


class GetGroupCalendarEventIsCancelled:
    """
    Egy konkrét csoportnaptár-esemény `is_cancelled` jelzőjét adja vissza.

    Példa:
        >>> is_cancelled = GetGroupCalendarEventIsCancelled(
        ...     ip="127.0.0.1",
        ...     group_calendar_event_id=UUID("12345678-1234-1234-1234-1234567890ab"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibatranszparenciához.
        group_calendar_event_id (UUID): A lekérdezni kívánt esemény azonosítója.

    Visszatérés:
        bool: Az esemény `is_cancelled` mezőjének értéke.

    Kivételek:
        RecordNotFoundError: Ha nincs esemény a megadott azonosítóval.
        DatabaseError: Váratlan adatbázishiba lekérdezés közben.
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
                        return db_group_calendar_event.is_cancelled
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
                        f"Váratlan adatbázishiba az is_cancelled mező lekérdezésekor: {exc}"
                    ),
                )
