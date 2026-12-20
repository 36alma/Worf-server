from uuid import UUID
from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import task_history_model
from services.user.utils.get.user_email import GetUserEmail
from services.user.utils.get.user_username import GetUserUsername
from typing import Any


class GetTaskHistoryByTaskID:
    """Task előzmények listázása task azonosító alapján."""

    # type: ignore[misc]
    def __new__(cls, ip: str, task_id: UUID, limit: int |
                None = 50) -> list[dict[str, str | datetime | UUID | dict[str, str | None]]]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    query = (
                        Session.query(task_history_model.TaskHistory)
                        .filter(task_history_model.TaskHistory.task_id == task_id)
                        .order_by(task_history_model.TaskHistory.created_at.desc())
                    )
                    if isinstance(limit, int) and limit > 0:
                        query = query.limit(limit)
                    db_history_rows = query.all()
                    history: list[dict[str, Any | str | datetime |
                                       UUID | dict[str, str | None]]] = []
                    for row in db_history_rows:
                        user_data: dict[str, str | None] | None = None
                        if isinstance(row.user_id, UUID):
                            user_data = {
                                "username": GetUserUsername(ip=ip, user_id=row.user_id),
                                "email": GetUserEmail(ip=ip, user_id=row.user_id),
                            }
                        history.append(
                            {
                                "id": row.id,
                                "task_id": row.task_id,
                                "user": user_data,
                                "action_type": row.action_type.value,
                                "old_value": row.old_value,
                                "new_value": row.new_value,
                                "created_at": row.created_at,
                            }
                        )
                    return history
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba task history lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)})
