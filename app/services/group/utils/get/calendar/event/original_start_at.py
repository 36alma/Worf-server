from datetime import datetime
from typing import Optional
from uuid import UUID

from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from models import group_calendar_event_model
from sqlalchemy.exc import SQLAlchemyError


class GetGroupCalendarEventOriginalStartAt:
    """
    Egy konkrét csoportnaptár-esemény `original_start_at` mezőjét adja vissza.

    Példa:
        >>> original_start_at = GetGroupCalendarEventOriginalStartAt(
        ...     ip="127.0.0.1",
        ...     group_calendar_event_id=UUID("12345678-1234-1234-1234-1234567890ab"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibatranszparenciához.
        group_calendar_event_id (UUID): A lekérdezni kívánt esemény azonosítója.

    Visszatérés:
        Optional[datetime]: Az eredeti előfordulás kezdő időpontja, ha van ilyen.

    Kivételek:
        RecordNotFoundError: Ha nincs esemény a megadott azonosítóval.
        DatabaseError: Váratlan adatbázishiba lekérdezés közben.
    """

    # type: ignore[misc]
    def __new__(cls, ip: str, group_calendar_event_id: UUID) -> Optional[datetime]:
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
                        return db_group_calendar_event.original_start_at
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
                        f"Váratlan adatbázishiba az original_start_at mező lekérdezésekor: {exc}"
                    ),
                )
