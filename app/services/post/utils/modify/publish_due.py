import datetime
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, config
from db.session import SessionLocal
from models import post_model
from models.post.post_status import PostStatus


@dataclass(frozen=True)
class DuePost:
    id: UUID
    title: str
    is_global: bool
    group_id: UUID | None
    category_id: UUID | None
    author_id: UUID


def PublishDuePosts() -> list[DuePost]:
    """
    A lejárt `publish_at`-ú `scheduled` bejegyzéseket publikálja egyetlen atomi
    `UPDATE ... RETURNING` utasítással, ezért több példány / worker egyidejű futása mellett is
    minden bejegyzés pontosan egyszer kerül `published` állapotba.
    A visszaadott lista alapján az értesítés kiküldhető.
    """
    now = datetime.datetime.now(config.Timezone_OBJ)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                rows = Session.execute(
                    update(post_model.Post)
                    .where(
                        post_model.Post.status == PostStatus.SCHEDULED.value,
                        post_model.Post.publish_at <= now,
                        post_model.Post.deleted_at.is_(None))
                    .values(status=PostStatus.PUBLISHED.value, updated_at=now)
                    .returning(
                        post_model.Post.id, post_model.Post.title, post_model.Post.is_global,
                        post_model.Post.group_id, post_model.Post.category_id, post_model.Post.author_id)
                ).all()
                return [DuePost(*row) for row in rows]
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=False, message="Váratlan adatbázishiba az időzített bejegyzések publikálásakor.",
            extra={"error_type": type(exc).__name__, "error_message": str(exc)})
