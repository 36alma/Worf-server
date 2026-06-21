from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import task_model


class DeleteTask:
    def __new__(cls, ip: str, task_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task is None:
                        raise RecordNotFoundError(
                            ip=ip, message=f"(TASK_ID:{task_id}) Task nem található.")
                    Session.delete(db_task)
                    logger.info(ip=ip, e=f"(TASK_ID:{task_id}) Task törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(TASK_ID:{task_id}) Váratlan adatbázishiba task törlésekor: {exc}")
