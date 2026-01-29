from uuid import UUID
from models import group_calendar_model
from db.session import SessionLocal
from core import DatabaseRecordError, DatabaseError,logger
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
    def __new__(cls, ip: str, group_id: UUID, calendar_name: str, calendar_description: str | None = None) -> UUID|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_calendar = group_calendar_model.GroupCalendar(
                        group_id=group_id,
                        calendar_name=calendar_name,
                        calendar_description=calendar_description
                    )
                    Session.add(new_group_calendar)
                    Session.commit()
                    logger.info(
                        ip=ip,
                        e=(
                            "Csoportnaptár létrehozva: "
                            f"{calendar_name} (GROUP_ID:{group_id}, ID:{new_group_calendar.id})"
                        ),
                    )
                    return new_group_calendar.id
            except IntegrityError:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) A csoportnaptár létrehozása sikertelen: integritási szabály sérült "
                        "— valószínűleg duplikált naptárnév a megadott csoportban."
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Váratlan adatbázishiba a csoportnaptár létrehozásakor: {exc}"
                    ),
                )
