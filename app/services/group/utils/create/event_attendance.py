import datetime
from uuid import UUID

from db.session import SessionLocal
from models import event_attendance_audit_model, event_attendance_model
from core import (
    DatabaseError,
    DatabaseRecordError,
    logger,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class MarkEventAttendance:
    """Egy felhasznalo tenyleges jelenletenek (utolagos) jelolese egy esemenyen.

    Egyetlen tranzakcioban: upsertli az `EventAttendance` sort (event_id, user_id
    parosonkent egy sor), majd append-only modon egy `EventAttendanceAudit` sort
    ir a valtozasrol (elozo/uj `attended` ertek, ki es mikor jelolte, milyen IP-rol).

    Visszateres:
        UUID: a `EventAttendance` rekord azonositoja.

    Kivetel dobhato ha:
        - adatbazis integritasi szabaly serul -> `DatabaseRecordError`
        - egyeb adatbazis hiba tortenik -> `DatabaseError`
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        event_id: UUID,
        user_id: UUID,
        attended: bool,
        marked_by_user_id: UUID,
        note: str | None = None,
    ) -> UUID:
        with SessionLocal() as session:
            attendance_id: UUID | None = None
            try:
                with session.begin():
                    db_attendance = (
                        session.query(event_attendance_model.EventAttendance)
                        .filter(
                            event_attendance_model.EventAttendance.event_id == event_id,
                            event_attendance_model.EventAttendance.user_id == user_id,
                        )
                        .first()
                    )
                    previous_attended: bool | None = None
                    if db_attendance is not None:
                        previous_attended = db_attendance.attended
                        db_attendance.attended = attended
                        db_attendance.note = note
                        db_attendance.marked_by_user_id = marked_by_user_id
                        db_attendance.modified_at = datetime.datetime.now(datetime.timezone.utc)
                        session.flush()
                        attendance_id = db_attendance.id
                    else:
                        new_attendance = event_attendance_model.EventAttendance(
                            event_id=event_id,
                            user_id=user_id,
                            attended=attended,
                            marked_by_user_id=marked_by_user_id,
                            note=note,
                        )
                        session.add(new_attendance)
                        session.flush()
                        attendance_id = new_attendance.id

                    session.add(
                        event_attendance_audit_model.EventAttendanceAudit(
                            event_attendance_id=attendance_id,
                            previous_attended=previous_attended,
                            new_attended=attended,
                            changed_by_user_id=marked_by_user_id,
                            ip=ip,
                        )
                    )
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(EVENT_ID:{event_id} USER_ID:{user_id}) Jelenlet jelolese sikertelen: "
                        f"integritasi szabaly serult. Reszletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(EVENT_ID:{event_id} USER_ID:{user_id}) "
                        f"Varatlan adatbazishiba a jelenlet jelolese soran: {exc}"
                    ),
                )

        logger.info(
            ip=ip,
            e=(
                f"EventAttendance jelolve (ID:{attendance_id}, EVENT:{event_id}, USER:{user_id}, "
                f"ATTENDED:{attended}, MARKED_BY:{marked_by_user_id})"
            ),
        )
        return attendance_id
