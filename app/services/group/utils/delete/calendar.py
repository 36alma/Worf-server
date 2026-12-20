from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
from db.session import SessionLocal
from models import group_calendar_model
from core import RecordNotFoundError, DatabaseError, logger


class DeleteGroupCalendar:
    """
    Csoportnaptár törlése az `id` alapján.

    Args:
        ip (str): A kérés indítójának IP címe.
        group_calendar_id (UUID): A törlendő naptár azonosítója.

    Returns:
        bool: `True`, ha a rekord létezett és törölve lett.

    Raises:
        RecordNotFoundError: Ha nincs ilyen csoportnaptár.
        DatabaseError: Váratlan adatbázishiba esetén.
    """

    def __new__(cls, ip: str, group_calendar_id: UUID) -> bool:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar = (
                        Session.query(group_calendar_model.GroupCalendar)
                        .filter(group_calendar_model.GroupCalendar.id == group_calendar_id)
                        .first()
                    )
                    if db_group_calendar:
                        Session.delete(db_group_calendar)
                        logger.info(ip, {"calendar_name": str(db_group_calendar.calendar_name), "group_calendar_id": str(db_group_calendar.id)}, "Csoportnaptár törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoportnaptár nem található a megadott azonosítóval.",
                            extra={"group_calendar_id": str(group_calendar_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoportnaptár törlésekor.",
                    extra={"error_type": type(exc).__name__, "group_calendar_id": str(group_calendar_id), "error_message": str(exc)},
                )
