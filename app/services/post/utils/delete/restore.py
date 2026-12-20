from typing import Literal
from uuid import UUID
from models import post_model
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError, logger


class RestorePost:
    """Kukába helyezett bejegyzés visszaállítása (a kitűzés nem áll vissza)."""
    def __new__(cls, ip: str, user_id: UUID, post_id: UUID) -> Literal[True]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = Session.query(post_model.Post).filter(
                        post_model.Post.id == post_id,
                        post_model.Post.deleted_at.is_not(None)).first()
                    if db_post is None:
                        raise RecordNotFoundError(
                            ip=ip, message="A kukában nem található ilyen bejegyzés.", extra={"post_id": str(post_id)})
                    db_post.deleted_at = None
                    db_post.deleted_by = None
                    logger.info(ip, {"user_id": str(user_id), "post_id": str(db_post.id)}, "Bejegyzés visszaállítva a kukából.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a bejegyzés visszaállításakor.",
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
