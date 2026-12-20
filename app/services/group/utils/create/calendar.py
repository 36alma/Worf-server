from uuid import UUID
from models import group_calendar_model
from db.session import SessionLocal
from core import DatabaseRecordError, DatabaseError, logger
from sqlalchemy.exc import SQLAlchemyError, IntegrityError


class CreateGroupCalendar():
    """
    Csoportnaptár rekordot hoz létre és visszaadja annak UUID azonosítóját.

    Példa:
        calendar_id = CreateGroupCalendar(
            ip="203.0.113.10",
            group_id=UUID("12345678-1234-5678-1234-567812345678"),
            calendar_name="Sprint naptár",
            calendar_description="Két hetes sprintek ütemezése"
        )

    Visszatérés:
        UUID: az újonnan létrehozott csoportnaptár azonosítója.

    Kivétel:
        DatabaseRecordError: ha integritási szabály sérül (pl. duplikált naptárnév ugyanabban a csoportban).
        DatabaseError: bármilyen egyéb, váratlan adatbázishiba esetén.
    """
    def __new__(cls, ip: str, group_id: UUID, calendar_name: str, calendar_description: str | None = None) -> UUID | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_calendar = group_calendar_model.GroupCalendar(
                        group_id=group_id,
                        calendar_name=calendar_name,
                        calendar_description=calendar_description
                    )
                    Session.add(new_group_calendar)
                    logger.info(ip, {"calendar_name": str(calendar_name), "group_id": str(group_id), "group_calendar_id": str(new_group_calendar.id)}, "Csoportnaptár létrehozva.")
                    return new_group_calendar.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        "A csoportnaptár létrehozása sikertelen: integritási szabály sérült "
                        "— valószínűleg duplikált naptárnév a megadott csoportban."
                    ),
                    extra={"error_type": type(exc).__name__, "group_id": str(group_id)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoportnaptár létrehozásakor.",
                    extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)},
                )
