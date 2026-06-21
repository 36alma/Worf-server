from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import task_comment_model


class DeleteTaskComment:
    def __new__(cls, ip: str, task_comment_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_comment = (
                        Session.query(task_comment_model.TaskComment)
                        .filter(task_comment_model.TaskComment.id == task_comment_id)
                        .first()
                    )
                    if db_comment is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(TASK_COMMENT_ID:{task_comment_id}) Task komment nem található.",
                        )
                    Session.delete(db_comment)
                    logger.info(
                        ip=ip, e=f"(TASK_COMMENT_ID:{task_comment_id}) Task komment törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=f"(TASK_COMMENT_ID:{task_comment_id}) Váratlan adatbázishiba komment törlésekor: {exc}",
            )
