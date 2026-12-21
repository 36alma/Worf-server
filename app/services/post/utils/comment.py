import datetime
import re
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import and_, exists, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import (
    DatabaseError, RecordNotFoundError, ValidationError, config, logger,
)
from core.security.data_encryption import DataEncryption
from db.session import SessionLocal
from models.post.post_comment import PostComment, PostReaction

MAX_COMMENT_LENGTH = 2000
REACTIONS = ("like", "love", "laugh", "celebrate", "wow", "sad")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_crypto: DataEncryption | None = None


def _cipher() -> DataEncryption:
    # A DataEncryption PBKDF2-vel (100k iteráció) származtat kulcsot, ezért példányonként drága: egyszer hozzuk létre.
    global _crypto
    if _crypto is None:
        _crypto = DataEncryption()
    return _crypto


def normalize_content(ip: str, content: str) -> str:
    clean = content.strip()
    if not clean or len(clean) > MAX_COMMENT_LENGTH or _CONTROL_RE.search(clean):
        raise ValidationError(
            ip=ip, message=f"A hozzászólás 1-{MAX_COMMENT_LENGTH} karakter lehet, vezérlőkarakter nélkül.", extra={})
    return clean


def _decrypt(value: str) -> str | None:
    try:
        return _cipher().decrypt(value)
    except ValueError:
        logger.error(False, {}, "Hozzászólás tartalmának visszafejtése sikertelen.")
        return None


@dataclass(frozen=True)
class CommentRef:
    id: UUID
    post_id: UUID
    author_id: UUID | None
    parent_id: UUID | None


@dataclass
class CommentItem:
    id: UUID
    author_id: UUID | None
    parent_id: UUID | None
    content: str | None
    created_at: datetime.datetime
    edited_at: datetime.datetime | None
    deleted: bool
    reactions: dict[str, int] = field(default_factory=lambda: {})
    my_reactions: list[str] = field(default_factory=lambda: [])
    replies: list["CommentItem"] = field(default_factory=lambda: [])


class LoadComment():
    """Nem törölt hozzászólás betöltése (hivatkozás: melyik poszt, ki a szerzője)."""
    def __new__(cls, ip: str, comment_id: UUID) -> CommentRef:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    row = Session.get(PostComment, comment_id)
                    if row is None or row.deleted_at is not None:
                        raise RecordNotFoundError(ip=ip, message="Hozzászólás nem található.", extra={"comment_id": str(comment_id)})
                    return CommentRef(row.id, row.post_id, row.author_id, row.parent_id)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a hozzászólás lekérdezésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class CreateComment():
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, author_id: UUID, content: str, parent_id: UUID | None,
    ) -> UUID:
        content = normalize_content(ip, content)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    if parent_id is not None:
                        parent = Session.get(PostComment, parent_id)
                        if parent is None or parent.deleted_at is not None or parent.post_id != post_id:
                            raise RecordNotFoundError(ip=ip, message="A válasz célja nem található ennél a bejegyzésnél.", extra={})
                        if parent.parent_id is not None:
                            raise ValidationError(ip=ip, message="Hozzászólásra adott válaszra nem lehet tovább válaszolni.", extra={})
                    comment = PostComment(
                        post_id=post_id, author_id=author_id, parent_id=parent_id, content=_cipher().encrypt(content))
                    Session.add(comment)
                    Session.flush()
                    logger.info(ip, {"author_id": str(author_id), "post_id": str(post_id), "comment_id": str(comment.id)}, "Hozzászólás létrehozva.")
                    return comment.id
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a hozzászólás létrehozásakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class ModifyComment():
    def __new__(cls, ip: str, comment_id: UUID, content: str) -> bool:  # type: ignore[misc]
        content = normalize_content(ip, content)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    row = Session.get(PostComment, comment_id)
                    if row is None or row.deleted_at is not None:
                        raise RecordNotFoundError(ip=ip, message="Hozzászólás nem található.", extra={"comment_id": str(comment_id)})
                    row.content = _cipher().encrypt(content)
                    row.edited_at = datetime.datetime.now(config.Timezone_OBJ)
                    logger.info(ip, {"comment_id": str(comment_id)}, "Hozzászólás módosítva.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a hozzászólás módosításakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class DeleteComment():
    """Soft delete: a tartalom azonnal törlődik (üres titkosított szöveg), a sor a szál miatt marad."""
    def __new__(cls, ip: str, comment_id: UUID, user_id: UUID) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    row = Session.get(PostComment, comment_id)
                    if row is None or row.deleted_at is not None:
                        raise RecordNotFoundError(ip=ip, message="Hozzászólás nem található.", extra={"comment_id": str(comment_id)})
                    row.deleted_at = datetime.datetime.now(config.Timezone_OBJ)
                    row.content = _cipher().encrypt("")
                    Session.query(PostReaction).filter(PostReaction.comment_id == comment_id).delete()
                    logger.info(ip, {"user_id": str(user_id), "comment_id": str(comment_id)}, "Hozzászólás törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a hozzászólás törlésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


def _reaction_maps(
    Session: OrmSession, comment_ids: list[UUID], user_id: UUID,
) -> tuple[dict[UUID, dict[str, int]], dict[UUID, list[str]]]:
    counts: dict[UUID, dict[str, int]] = {}
    mine: dict[UUID, list[str]] = {}
    if not comment_ids:
        return counts, mine
    count_rows = Session.execute(
        select(PostReaction.comment_id, PostReaction.emoji, func.count())
        .where(PostReaction.comment_id.in_(comment_ids))
        .group_by(PostReaction.comment_id, PostReaction.emoji)
    ).all()
    for comment_id, emoji, count in count_rows:
        counts.setdefault(comment_id, {})[emoji] = count
    mine_rows = Session.execute(
        select(PostReaction.comment_id, PostReaction.emoji)
        .where(PostReaction.comment_id.in_(comment_ids), PostReaction.user_id == user_id)
    ).all()
    for comment_id, emoji in mine_rows:
        mine.setdefault(comment_id, []).append(emoji)
    return counts, mine


class GetComments():
    """
    A bejegyzés hozzászólásai lapozva (felső szintű hozzászólások régebbi→újabb, alattuk a válaszok).
    A törölt felső szintű hozzászólás csak akkor jelenik meg (tartalom nélkül), ha van látható válasza.
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, user_id: UUID, page_number: int, limit: int,
    ) -> tuple[int, list[CommentItem]]:
        reply = PostComment.__table__.alias("reply")
        visible_reply = exists().where(
            and_(reply.c.parent_id == PostComment.id, reply.c.deleted_at.is_(None)))
        top_filter = and_(
            PostComment.post_id == post_id, PostComment.parent_id.is_(None),
            (PostComment.deleted_at.is_(None)) | visible_reply)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    total = Session.scalar(select(func.count()).select_from(PostComment).where(top_filter)) or 0
                    tops = list(Session.scalars(
                        select(PostComment).where(top_filter)
                        .order_by(PostComment.created_at, PostComment.id)
                        .limit(limit).offset((page_number - 1) * limit)))
                    top_ids = [t.id for t in tops]
                    replies = list(Session.scalars(
                        select(PostComment)
                        .where(PostComment.parent_id.in_(top_ids), PostComment.deleted_at.is_(None))
                        .order_by(PostComment.created_at, PostComment.id))) if top_ids else []
                    counts, mine = _reaction_maps(Session, top_ids + [r.id for r in replies], user_id)

                    def build(row: PostComment) -> CommentItem:
                        deleted = row.deleted_at is not None
                        return CommentItem(
                            id=row.id,
                            author_id=None if deleted else row.author_id,
                            parent_id=row.parent_id,
                            content=None if deleted else _decrypt(row.content),
                            created_at=row.created_at,
                            edited_at=row.edited_at,
                            deleted=deleted,
                            reactions=counts.get(row.id, {}),
                            my_reactions=sorted(mine.get(row.id, [])),
                        )
                    items = {t.id: build(t) for t in tops}
                    for r in replies:
                        items[r.parent_id].replies.append(build(r))  # type: ignore[index]
                    return total, [items[i] for i in top_ids]
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a hozzászólások lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class SetReaction():
    """Reakció felvétele (idempotens). True, ha új volt."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, user_id: UUID, post_id: UUID, comment_id: UUID | None, emoji: str,
    ) -> bool:
        if emoji not in REACTIONS:
            raise ValidationError(ip=ip, message=f"Érvénytelen reakció. Megengedett: {', '.join(REACTIONS)}.", extra={})
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    if comment_id is not None:
                        comment = Session.get(PostComment, comment_id)
                        if comment is None or comment.deleted_at is not None or comment.post_id != post_id:
                            raise RecordNotFoundError(ip=ip, message="A hozzászólás nem található ennél a bejegyzésnél.", extra={})
                    query = select(PostReaction.id).where(
                        PostReaction.post_id == post_id, PostReaction.user_id == user_id, PostReaction.emoji == emoji,
                        PostReaction.comment_id.is_(None) if comment_id is None else PostReaction.comment_id == comment_id)
                    if Session.scalar(query) is not None:
                        return False
                    Session.add(PostReaction(post_id=post_id, comment_id=comment_id, user_id=user_id, emoji=emoji))
                    return True
        except IntegrityError:
            return False  # párhuzamos kérés már felvette
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a reakció mentésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class RemoveReaction():
    """Reakció törlése (idempotens). True, ha volt mit törölni."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, user_id: UUID, post_id: UUID, comment_id: UUID | None, emoji: str,
    ) -> bool:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    query = Session.query(PostReaction).filter(
                        PostReaction.post_id == post_id, PostReaction.user_id == user_id, PostReaction.emoji == emoji,
                        PostReaction.comment_id.is_(None) if comment_id is None else PostReaction.comment_id == comment_id)
                    return query.delete() > 0
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a reakció törlésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class GetPostReactionSummary():
    """A bejegyzés (nem a hozzászólások) reakcióinak összesítése: (darabszám emojinként, a felhasználó reakciói)."""
    def __new__(cls, ip: str, user_id: UUID, post_id: UUID) -> tuple[dict[str, int], list[str]]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    counts = {
                        emoji: count for emoji, count in Session.execute(
                            select(PostReaction.emoji, func.count())
                            .where(PostReaction.post_id == post_id, PostReaction.comment_id.is_(None))
                            .group_by(PostReaction.emoji))
                    }
                    mine = sorted(Session.scalars(
                        select(PostReaction.emoji).where(
                            PostReaction.post_id == post_id, PostReaction.comment_id.is_(None),
                            PostReaction.user_id == user_id)))
                    return counts, mine
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a reakciók lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
