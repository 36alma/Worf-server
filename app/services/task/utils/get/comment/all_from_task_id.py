from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import task_comment_model
from datetime import datetime

class GetTaskCommentsByTaskID:
    def __new__(cls, ip: str, task_id: UUID, limit: int | None = 50) -> list[dict[str,UUID | str | datetime | None]]:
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
                    return [
                        {
                            "id": db_comment.id,
                            "task_id": db_comment.task_id,
                            "author_id": db_comment.author_id,
                            "comment": db_comment.comment,
                            "created_at": db_comment.created_at,
                            "updated_at": db_comment.updated_at,
                        }
                        for db_comment in db_comments
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(ip=ip, message=f"Váratlan adatbázishiba task komment lekérdezésekor: {exc}")
