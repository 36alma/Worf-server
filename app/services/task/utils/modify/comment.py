import datetime
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, config, logger
from db.session import SessionLocal
from models import task_comment_model


class ModifyTaskComment:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        task_comment_id: UUID,
        comment: str,
    ) -> list[str] | None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_comment = (
                        Session.query(task_comment_model.TaskComment)
                        .filter(task_comment_model.TaskComment.id == task_comment_id)
                        .first()
                    )
                    if db_comment is None:
                        return None
                    db_comment.comment = comment
                    db_comment.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                    logger.info(ip, {"task_comment_id": str(task_comment_id)}, "Task komment módosítva.")
                    return ["comment"]
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba task komment módosításakor.",
                extra={"error_type": type(exc).__name__, "task_comment_id": str(task_comment_id), "error_message": str(exc)},
            )
