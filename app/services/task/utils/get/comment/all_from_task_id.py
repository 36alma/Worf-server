from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal, logger
from models import task_comment_model
from datetime import datetime
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_email import GetUserEmail
from services.task.utils.get.cover import TaskIDCorver


class GetTaskCommentsByTaskID:
    """Task kommentek listázása task azonosító alapján."""

    # type: ignore[misc]
    def __new__(cls, ip: str, task_id: UUID, limit: int |
                None = 50) -> list[dict[str, str | None | datetime | dict[str, str | None]]] | None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    query = (
                        Session.query(task_comment_model.TaskComment)
                        .filter(task_comment_model.TaskComment.task_id == task_id)
                        .order_by(task_comment_model.TaskComment.created_at.asc())
                    )
                    if isinstance(limit, int) and limit > 0:
                        query = query.limit(limit)
                    db_comments = query.all()
                    logger.debug(False, {"count": len(db_comments)}, "Task kommentek lekérdezve.")
                    data: list[dict[str, str | None | datetime | dict[str, str | None]]] = []
                    for db_comment in db_comments:
                        temp_dict: dict[str, str | None | datetime | dict[str, str | None]] = {}
                        temp_dict["id"] = TaskIDCorver().encode(db_comment.id)
                        temp_dict["task_id"] = TaskIDCorver().encode(db_comment.task_id)
                        temp_dict["comment"] = db_comment.comment
                        temp_dict["created_at"] = db_comment.created_at
                        temp_dict["updated_at"] = db_comment.updated_at
                        if isinstance(db_comment.author_id, UUID):
                            temp_dict["author"] = {
                                "author_email": GetUserEmail(ip=ip, user_id=db_comment.author_id),
                                "author_fullname": GetUserFullName(ip=ip, user_id=db_comment.author_id)
                            }
                        data.append(temp_dict)
                    logger.debug(False, {"count": len(data)}, "Task komment lista összeállítva.")
                    return data
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba task komment lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)})
