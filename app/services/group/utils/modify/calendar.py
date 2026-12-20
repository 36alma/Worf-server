from uuid import UUID
from db.session import SessionLocal
from models import group_calendar_model
from core import AppError, RecordNotFoundError, DatabaseRecordError, DatabaseError, logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class ModifyGroupCalendar:
    """
    Csoportnaptár nevének és/vagy leírásának módosítása.

    Használat:
        msg = ModifyGroupCalendar(
            ip="127.0.0.1",
            group_calendar_id=UUID("12345678-1234-5678-1234-567812345678"),
            calendar_name="Új naptárnév",
            calendar_description="Frissített leírás"
        )

    Paraméterek:
        ip (str): a hívó IP címe naplózáshoz.
        group_calendar_id (UUID): a módosítandó csoportnaptár azonosítója.
        calendar_name (str | None): új naptárnév; opcionális.
        calendar_description (str | None): új leírás; opcionális.

    Visszatérés:
        str | None: végrehajtott módosítás(ok)ról szóló üzenet.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_calendar_id: UUID,
        calendar_name: str | None = None,
        calendar_description: str | None = None,
    ):
        if calendar_name is None and calendar_description is None:
            raise AppError(
                ip=ip,
                message="A csoportnaptár módosításához add meg a 'calendar_name' vagy 'calendar_description' paramétert.",
                extra={},
            )

        updates: list[str] = []

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar = (
                        Session.query(group_calendar_model.GroupCalendar)
                        .filter(group_calendar_model.GroupCalendar.id == group_calendar_id)
                        .first()
                    )

                    if db_group_calendar:
                        if calendar_name is not None:
                            db_group_calendar.calendar_name = calendar_name
                            updates.append(f"Csoportnaptár név módosítva: {calendar_name}")
                            logger.info(ip, {"calendar_name": str(db_group_calendar.calendar_name), "group_calendar_id": str(db_group_calendar.id)}, "Csoportnaptár név módosítva.")

                        if calendar_description is not None:
                            db_group_calendar.calendar_description = calendar_description
                            updates.append(
                                f"Csoportnaptár leírás módosítva: {calendar_description}"
                            )
                            logger.info(ip, {"calendar_description": str(db_group_calendar.calendar_description), "group_calendar_id": str(db_group_calendar.id)}, "Csoportnaptár leírás módosítva.")
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoportnaptár nem található a módosításhoz.",
                            extra={"group_calendar_id": str(group_calendar_id)},
                        )

                if len(updates) == 1:
                    return updates[0]
                elif len(updates) == 2:
                    return " és ".join(updates)
                return None

            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A csoportnaptár módosítása sikertelen: integritási szabály sérült.",
                    extra={"error_type": type(exc).__name__, "group_calendar_id": str(group_calendar_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoportnaptár módosításakor.",
                    extra={"error_type": type(exc).__name__, "group_calendar_id": str(group_calendar_id), "error_message": str(exc)},
                )
