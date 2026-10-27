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
                            ip=ip, message=f"(POST_ID:{post_id}) A kukában nem található ilyen bejegyzés.")
                    db_post.deleted_at = None
                    db_post.deleted_by = None
                    logger.info(
                        ip=ip, e=f"(USER_ID:{user_id}) Bejegyzés visszaállítva a kukából: (Post_id: {db_post.id})")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POST_ID:{post_id}) Váratlan adatbázishiba a bejegyzés visszaállításakor: {exc}")
