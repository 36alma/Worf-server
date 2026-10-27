import datetime
from typing import Literal
from uuid import UUID
from models import post_model
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError, logger, config


class PurgePost:
    """Csak a kukában lévő bejegyzés végleges törlése."""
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
                    Session.delete(db_post)
                    logger.info(
                        ip=ip, e=f"(USER_ID:{user_id}) Bejegyzés véglegesen törölve: (Post_id: {post_id})")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POST_ID:{post_id}) Váratlan adatbázishiba a bejegyzés végleges törlésekor: {exc}")


def PurgeExpiredPosts(retention_days: int) -> int:
    """A `retention_days` napnál régebben kukába tett bejegyzések végleges törlése (CleanupScheduler hívja)."""
    cutoff = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=retention_days)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                return Session.query(post_model.Post).filter(
                    post_model.Post.deleted_at.is_not(None),
                    post_model.Post.deleted_at < cutoff,
                ).delete(synchronize_session=False)
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=False, message=f"Váratlan adatbázishiba a lejárt bejegyzések törlésekor: {exc}")
