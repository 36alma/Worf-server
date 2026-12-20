import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import (
    DatabaseError, DatabaseRecordError, RecordNotFoundError, ValidationError, logger,
)
from db.session import SessionLocal
from models.post.post_tag import PostTag, PostTagLink

MAX_TAGS_PER_POST = 10
_NAME_RE = re.compile(r"^[^\x00-\x1f\x7f]{1,32}$")


def normalize_tag_name(ip: str, name: str) -> tuple[str, str]:
    """(megjelenített név, egyediségi kulcs) - szóközök egységesítve, kisbetűs kulcs."""
    clean = " ".join(name.split())
    if not _NAME_RE.match(clean):
        raise ValidationError(ip=ip, message="A címke neve 1-32 karakter lehet, vezérlőkarakter nélkül.", extra={})
    return clean, clean.casefold()


class CreatePostTag():
    def __new__(cls, ip: str, name: str, group_id: UUID | None, created_by: UUID | None) -> UUID:  # type: ignore[misc]
        clean, key = normalize_tag_name(ip, name)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    tag = PostTag(name=clean, name_key=key, group_id=group_id, created_by=created_by)
                    Session.add(tag)
                    Session.flush()
                    logger.info(ip, {"tag_id": str(tag.id)}, "Bejegyzés címke létrehozva.")
                    return tag.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen címke létrehozás: ilyen nevű címke már létezik.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címke létrehozásakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class DeletePostTag():
    """Címke törlése; a bejegyzésekről is lekerül (CASCADE). A `group_id` a scope védelme."""
    def __new__(cls, ip: str, tag_id: UUID, group_id: UUID | None) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    tag = Session.get(PostTag, tag_id)
                    if tag is None or tag.group_id != group_id:
                        raise RecordNotFoundError(ip=ip, message="Címke nem található.", extra={"tag_id": str(tag_id)})
                    Session.query(PostTagLink).filter(PostTagLink.tag_id == tag_id).delete()
                    Session.delete(tag)
                    logger.info(ip, {"tag_id": str(tag_id)}, "Bejegyzés címke törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címke törlésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class GetPostTags():
    """Egy scope (globális / csoport) címkéi név szerint rendezve."""
    def __new__(cls, ip: str, group_id: UUID | None, limit: int = 200) -> list[PostTag]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    query = Session.query(PostTag)
                    query = query.filter(
                        PostTag.group_id.is_(None) if group_id is None else PostTag.group_id == group_id)
                    rows = query.order_by(PostTag.name_key).limit(limit).all()
                    Session.expunge_all()
                    return rows
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címkék lekérdezésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class ResolvePostTags():
    """Ellenőrzi a címkéket a poszt scope-ja szerint, és az egyedi azonosítók listáját adja vissza."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, tag_ids: list[UUID], is_global: bool, group_id: UUID | None,
    ) -> list[UUID]:
        unique = list(dict.fromkeys(tag_ids))
        if len(unique) > MAX_TAGS_PER_POST:
            raise ValidationError(ip=ip, message=f"Egy bejegyzéshez legfeljebb {MAX_TAGS_PER_POST} címke adható.", extra={})
        if not unique:
            return []
        expected_group = None if is_global else group_id
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    rows = Session.query(PostTag.id, PostTag.group_id).filter(PostTag.id.in_(unique)).all()
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címkék ellenőrzésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        found = {row.id: row.group_id for row in rows}
        missing = [t for t in unique if t not in found]
        if missing:
            raise RecordNotFoundError(ip=ip, message="Egy vagy több címke nem található.", extra={})
        if any(g != expected_group for g in found.values()):
            raise ValidationError(ip=ip, message="A címke nem tartozik a bejegyzés scope-jához (globális/csoport).", extra={})
        return unique


class SetPostTags():
    """A bejegyzés címkéinek cseréje. True, ha a készlet változott."""
    def __new__(cls, ip: str, post_id: UUID, tag_ids: list[UUID]) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    current = set(Session.scalars(
                        select(PostTagLink.tag_id).where(PostTagLink.post_id == post_id)).all())
                    wanted = set(tag_ids)
                    if current == wanted:
                        return False
                    for tag_id in current - wanted:
                        Session.query(PostTagLink).filter(
                            PostTagLink.post_id == post_id, PostTagLink.tag_id == tag_id).delete()
                    for tag_id in wanted - current:
                        Session.add(PostTagLink(post_id=post_id, tag_id=tag_id))
                    logger.info(ip, {"post_id": str(post_id)}, "Címkék módosítva.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címkék mentésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class GetTagsOfPost():
    def __new__(cls, ip: str, post_id: UUID) -> list[tuple[UUID, str]]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    rows = (
                        Session.query(PostTag.id, PostTag.name)
                        .join(PostTagLink, PostTagLink.tag_id == PostTag.id)
                        .filter(PostTagLink.post_id == post_id)
                        .order_by(PostTag.name_key).all())
                    return [(row.id, row.name) for row in rows]
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a címkék lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
