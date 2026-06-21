from uuid import UUID
from db.session import SessionLocal
from models import group_calendar_model
from core import DatabaseError, RecordNotFoundError
from sqlalchemy.exc import SQLAlchemyError


class GetGroupCalendarAllFromGroupID():
    """
    Visszaadja egy csoport összes csoportnaptárának azonosítóit.

    Példa::

        calendars = GetGroupCalendarAllFromGroupID(
            ip="203.0.113.10",
            group_id=UUID("12345678-1234-1234-1234-1234567890ab"),
        )
        print(calendars)  # [UUID("..."), UUID("...")]

    Visszatérési érték:
        - list[UUID]: a csoporthoz tartozó csoportnaptárak `id` mezői.

    Kivételek:
        - RecordNotFoundError: ha a csoporthoz nem tartozik egyetlen csoportnaptár sem.
        - DatabaseError: bármilyen váratlan SQLAlchemy adatbázishiba esetén.
    """
    def __new__(cls, ip: str, group_id: UUID) -> list[UUID]:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendars = (
                        Session.query(group_calendar_model.GroupCalendar)
                        .filter(group_calendar_model.GroupCalendar.group_id == group_id)
                        .all()
                    )
                    if db_group_calendars:
                        return [calendar.id for calendar in db_group_calendars]
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id}) "
                                "Nem található csoportnaptár a megadott csoportazonosítóval."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) "
                        f"Váratlan adatbázishiba a csoportnaptárak lekérdezésekor: {exc}"
                    ),
                )
