import datetime

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, config
from db.session import SessionLocal
from models import post_model
from models.post.post_status import PostStatus


def ArchiveExpiredPosts() -> int:
    """
    A lejárt (`expires_at` <= most) publikált bejegyzéseket archiválja, és leveszi a kitűzésüket.
    Egyetlen atomi `UPDATE`, ezért több példány egyidejű futása mellett is biztonságos.
    Az `expires_at` megmarad, így látszik, mikor járt le.
    """
    now = datetime.datetime.now(config.Timezone_OBJ)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                return Session.execute(
                    update(post_model.Post)
                    .where(
                        post_model.Post.status == PostStatus.PUBLISHED.value,
                        post_model.Post.expires_at <= now,
                        post_model.Post.deleted_at.is_(None))
                    .values(status=PostStatus.ARCHIVED.value, is_pinned=False, pinned_at=None, updated_at=now)
                ).rowcount
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=False, message="Váratlan adatbázishiba a lejárt bejegyzések archiválásakor.",
            extra={"error_type": type(exc).__name__, "error_message": str(exc)})
