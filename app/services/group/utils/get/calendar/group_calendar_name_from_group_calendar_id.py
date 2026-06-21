from uuid import UUID
from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from sqlalchemy.exc import SQLAlchemyError
from models import group_calendar_model


class GetGroupCalendarNameFromGroupCalendarID():
    """
    Csoportnaptár nevének lekérése azonosító alapján.

    Használat::

        calendar_name = GetGroupCalendarNameFromGroupCalendarID(ip="127.0.0.1", group_calendar_id=uuid_obj)

    Visszatérési érték:
    - str: a megtalált csoportnaptár `calendar_name` mezője.

    Kivétel:
    - RecordNotFoundError: ha a megadott `group_calendar_id` nem létezik.
    - DatabaseError: bármely SQLAlchemy adatbázishiba esetén.
    """
    def __new__(cls, ip: str, group_calendar_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar = Session.query(
                        group_calendar_model.GroupCalendar).filter(
                        group_calendar_model.GroupCalendar.id == group_calendar_id).first()
                    if db_group_calendar:
                        return db_group_calendar.calendar_name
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
