from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models.post.post_revision import PostRevision

MAX_REVISIONS = 20


def SaveRevision(Session: OrmSession, post_id: UUID, title: str, content: str, changed_by: UUID | None) -> int:
    """
    A megadott (már nyitott) tranzakcióban elmenti a bejegyzés eddigi állapotát új verzióként, és
    a `MAX_REVISIONS`-nál régebbi verziókat törli. A hívó zárolja a poszt sorát, így a verziószám nem ütközik.
    """
    version = (Session.scalar(
        select(func.max(PostRevision.version)).where(PostRevision.post_id == post_id)) or 0) + 1
    Session.add(PostRevision(
        post_id=post_id, version=version, title=title, content=content, changed_by=changed_by))
    Session.query(PostRevision).filter(
        PostRevision.post_id == post_id, PostRevision.version <= version - MAX_REVISIONS,
    ).delete(synchronize_session=False)
    return version


@dataclass(frozen=True)
class RevisionItem:
    version: int
    title: str
    content: str
    changed_by: UUID | None
    created_at: datetime


class ListRevisions():
    """Verziók lapozva, legfrissebb elöl: (összesen, [RevisionItem])."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, page_number: int, limit: int,
    ) -> tuple[int, list[RevisionItem]]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    total = Session.scalar(
                        select(func.count()).select_from(PostRevision).where(PostRevision.post_id == post_id)) or 0
                    rows = Session.scalars(
                        select(PostRevision).where(PostRevision.post_id == post_id)
                        .order_by(PostRevision.version.desc())
                        .limit(limit).offset((page_number - 1) * limit)).all()
                    return total, [
                        RevisionItem(r.version, r.title, r.content, r.changed_by, r.created_at) for r in rows]
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a verziók lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class GetRevision():
    def __new__(cls, ip: str, post_id: UUID, version: int) -> RevisionItem:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    r = Session.scalar(select(PostRevision).where(
                        PostRevision.post_id == post_id, PostRevision.version == version))
                    if r is None:
                        raise RecordNotFoundError(ip=ip, message=f"A(z) {version}. verzió nem található.", extra={"post_id": str(post_id)})
                    return RevisionItem(r.version, r.title, r.content, r.changed_by, r.created_at)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a verzió lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
