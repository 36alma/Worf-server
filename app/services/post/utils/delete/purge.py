from services.audit import writer as audit
from services.audit.actions import AuditAction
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
                            ip=ip, message="A kukában nem található ilyen bejegyzés.", extra={"post_id": str(post_id)})
                    audit.record(Session, AuditAction.POST_PURGED, actor=user_id, target_type="post",
                                 target_id=post_id)
                    Session.delete(db_post)
                    logger.info(ip, {"user_id": str(user_id), "post_id": str(post_id)}, "Bejegyzés véglegesen törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a bejegyzés végleges törlésekor.",
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


def PurgeExpiredPosts(retention_days: int) -> int:
    """A `retention_days` napnál régebben kukába tett bejegyzések végleges törlése (CleanupScheduler hívja)."""
    cutoff = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=retention_days)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                purged = Session.query(post_model.Post).filter(
                    post_model.Post.deleted_at.is_not(None),
                    post_model.Post.deleted_at < cutoff,
                ).delete(synchronize_session=False)
                if purged:
                    audit.record(Session, AuditAction.POST_PURGED, actor_type="system", details={"count": purged})
                return purged
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=False, message="Váratlan adatbázishiba a lejárt bejegyzések törlésekor.",
            extra={"error_type": type(exc).__name__, "error_message": str(exc)})
