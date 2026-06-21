from typing import Literal
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import task_category


class DeleteTaskCategory:
    def __new__(cls, ip: str, task_category_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_category = (
                        Session.query(task_category.TaskCategory)
                        .filter(task_category.TaskCategory.id == task_category_id)
                        .first()
                    )
                    if db_category is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(TASK_CATEGORY_ID:{task_category_id}) Task kategória nem található.",
                        )
                    Session.delete(db_category)
                    logger.info(
                        ip=ip, e=f"(TASK_CATEGORY_ID:{task_category_id}) Task kategória törölve.")
                    return True
                except IntegrityError as exc:
                    raise DatabaseRecordError(
                        ip=ip,
                        message=(
                            f"(TASK_CATEGORY_ID:{task_category_id}) "
                            f"Sikertelen task kategória törlés: integritási szabály sérül. {exc}"
                        ),
                    )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message=f"(TASK_CATEGORY_ID:{task_category_id}) Váratlan adatbázishiba törléskor: {exc}",
                    )
