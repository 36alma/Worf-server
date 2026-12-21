from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import meeting_minutes_model
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from services.minutes.utils.get.tags import LoadTagsByMinutesIds


def ListMeetingMinutesVersions(ip: str, minutes_id: UUID, group_id: UUID) -> list[MeetingMinutesSchema]:
    """Egy jegyzőkönyv összes verziója (újabbtól a régebbi felé).

    A `minutes_id` a lánc bármelyik tagja lehet: az 1. verzió `root_minutes_id`-ja
    NULL (ő maga a gyökér), a későbbiek a gyökér id-jára mutatnak.
    """
    MinutesRow = meeting_minutes_model.MeetingMinutes
    try:
        with SessionLocal() as Session:
            with Session.begin():
                current = Session.query(MinutesRow).filter(
                    MinutesRow.id == minutes_id, MinutesRow.group_id == group_id,
                    MinutesRow.deleted_at.is_(None)).first()
                if current is None:
                    raise RecordNotFoundError(
                        ip=ip,
                        message="A jegyzőkönyv nem található ebben a csoportban.",
                        extra={"minutes_id": str(minutes_id), "group_id": str(group_id)},
                    )
                root_minutes_id = current.root_minutes_id or current.id
                db_rows = (
                    Session.query(MinutesRow)
                    .filter(
                        MinutesRow.group_id == group_id,
                        MinutesRow.deleted_at.is_(None),
                        or_(MinutesRow.id == root_minutes_id, MinutesRow.root_minutes_id == root_minutes_id),
                    )
                    .order_by(MinutesRow.version.desc(), MinutesRow.created_at.desc())
                    .all()
                )
                tags_by_minutes = LoadTagsByMinutesIds(Session, [row.id for row in db_rows])
                return [
                    MeetingMinutesSchema.model_validate(row).model_copy(
                        update={"tags": tags_by_minutes.get(row.id, [])})
                    for row in db_rows
                ]
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba a jegyzőkönyv-verziók lekérdezésekor.",
            extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
