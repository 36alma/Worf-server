from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, logger
from db.session import SessionLocal
from models.post.post_read import PostRead


def _mark(user_id: UUID, post_ids: list[UUID]) -> int:
    with SessionLocal() as Session:
        with Session.begin():
            existing = set(Session.scalars(
                select(PostRead.post_id).where(PostRead.user_id == user_id, PostRead.post_id.in_(post_ids))))
            missing = [p for p in post_ids if p not in existing]
            for post_id in missing:
                Session.add(PostRead(post_id=post_id, user_id=user_id))
            return len(missing)


class MarkPostsRead():
    """Olvasottnak jelöli a bejegyzéseket (idempotens). Az újonnan megjelöltek számát adja vissza."""
    def __new__(cls, ip: str, user_id: UUID, post_ids: list[UUID]) -> int:  # type: ignore[misc]
        unique = list(dict.fromkeys(post_ids))
        if not unique:
            return 0
        try:
            try:
                marked = _mark(user_id, unique)
            except IntegrityError:
                # párhuzamos jelölés ütközött: a második próbálkozás már látja a másik sorait
                marked = _mark(user_id, unique)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba az olvasottság mentésekor.", extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
        if marked:
            logger.debug(ip, {"marked": marked, "user_id": str(user_id)}, "Bejegyzések olvasottnak jelölve.")
        return marked


class GetReadPostIds():
    """A megadott bejegyzések közül azok, amiket a felhasználó már olvasottnak jelölt."""
    def __new__(cls, ip: str, user_id: UUID, post_ids: list[UUID]) -> set[UUID]:  # type: ignore[misc]
        if not post_ids:
            return set()
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    return set(Session.scalars(
                        select(PostRead.post_id).where(PostRead.user_id == user_id, PostRead.post_id.in_(post_ids))))
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba az olvasottság lekérdezésekor.", extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})


class GetPostReaders():
    """A bejegyzést olvasottnak jelölők lapozva (legfrissebb elöl): (összesen, [(user_id, read_at)])."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, page_number: int, limit: int,
    ) -> tuple[int, list[tuple[UUID, datetime]]]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    total = Session.scalar(
                        select(func.count()).select_from(PostRead).where(PostRead.post_id == post_id)) or 0
                    rows = Session.execute(
                        select(PostRead.user_id, PostRead.read_at)
                        .where(PostRead.post_id == post_id)
                        .order_by(PostRead.read_at.desc())
                        .limit(limit).offset((page_number - 1) * limit)).all()
                    return total, [(row.user_id, row.read_at) for row in rows]
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba az olvasók lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
