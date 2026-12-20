from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import task_comment_model


class CreateTaskComment:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        task_id: UUID,
        author_id: UUID | None,
        comment: str,
    ) -> UUID:
        if not comment.strip():
            raise ValidationError(ip=ip, message="A komment nem lehet üres.", extra={})

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_comment = task_comment_model.TaskComment(
                        task_id=task_id,

                        author_id=author_id,
                        comment=comment.strip()
                    )
                    Session.add(db_comment)
                    Session.flush()
                    db_comment_id = db_comment.id
                    logger.info(ip, {"db_comment_id": str(db_comment_id)}, "Task komment létrehozva.")
                    return db_comment_id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen task komment létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba komment létrehozáskor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
