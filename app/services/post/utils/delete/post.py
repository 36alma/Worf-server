import datetime
from typing import Literal
from uuid import UUID
from models import post_model
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError, logger, config


class DeletePost:
    """
    Bejegyzést a kukába helyez (soft delete) a `post_id` azonosító alapján.

    A sor megmarad `deleted_at`/`deleted_by` jelöléssel, a kitűzése megszűnik. A kukából
    a `RestorePost` állítja vissza, a `PurgePost` / a takarító (`PurgeExpiredPosts`) törli véglegesen.

    Returns:
        Literal[True]: sikeres kukába helyezés esetén.

    Raises:
        RecordNotFoundError: Ha a `post_id`-hoz nincs (nem kukázott) bejegyzés.
        DatabaseError: Ha SQLAlchemy adatbázishiba történik.
    """
    def __new__(cls, ip: str, user_id: UUID, post_id: UUID) -> None | Literal[True]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = Session.query(post_model.Post).filter(
                        post_model.Post.id == post_id,
                        post_model.Post.deleted_at.is_(None)).first()
                    if db_post is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Bejegyzés nem található.", extra={"post_id": str(post_id)})
                    db_post.deleted_at = datetime.datetime.now(config.Timezone_OBJ)
                    db_post.deleted_by = user_id
                    db_post.is_pinned = False
                    db_post.pinned_at = None
                    logger.info(ip, {"user_id": str(user_id), "post_title": str(db_post.title), "post_id": str(db_post.id)}, "Bejegyzés kukába helyezve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a bejegyzés törlésekor.",
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
