from uuid import UUID
from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from sqlalchemy.exc import SQLAlchemyError
from models import group_calendar_model


class GetGroupCalendarDescriptionFromGroupCalendarID():
    """
    Csoportnaptár leírását adja vissza a megadott `group_calendar_id` alapján.

    Példa:
        >>> desc = GetGroupCalendarDescriptionFromGroupCalendarID(
        ...     ip="203.0.113.10",
        ...     group_calendar_id=UUID("12345678-1234-1234-1234-1234567890ab"),
        ... )
        >>> print(desc)
        "Marketing csapat heti álló megbeszélései"

    Visszatérés:
        - `str`: a naptár leírása, ha létezik.
        - `None`: ha a rekord megtalálható, de a leírás mező üres.

    Kivételek:
        - `RecordNotFoundError`: ha a megadott azonosítóval nem található csoportnaptár.
        - `DatabaseError`: bármely váratlan adatbázishiba lekérdezés közben.
    """
    def __new__(cls, ip: str, group_calendar_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar = Session.query(
                        group_calendar_model.GroupCalendar).filter(
                        group_calendar_model.GroupCalendar.id == group_calendar_id).first()
                    if db_group_calendar:
                        return db_group_calendar.calendar_description
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_CALENDAR_ID:{group_calendar_id}) "
                                "Csoportnaptár nem található a megadott azonosítóval."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_CALENDAR_ID:{group_calendar_id}) "
                        f"Váratlan adatbázishiba a csoportnaptár lekérdezésekor: {exc}"
                    ),
                )
