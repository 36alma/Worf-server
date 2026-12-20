from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, RecordNotFoundError, ValidationError
from db.session import SessionLocal
from models.files.files import Files
from models.minutes.meeting_minutes_model import MeetingMinutes
from models.post.post_link import PostLink
from models.task.task_model import Task
from models.task.task_sprint import TaskSprintModel

MAX_LINKS_PER_POST = 10
ENTITY_TYPES = ("task", "sprint", "minutes", "file")


@dataclass(frozen=True)
class LinkItem:
    entity_type: str
    entity_id: UUID
    label: str


def _cover(entity_type: str):  # type: ignore[no-untyped-def]
    # Késői import: a services.task / services.minutes csomagok betöltése körkörös importot okozna.
    if entity_type == "task":
        from services.task.utils.get.cover import TaskIDCorver
        return TaskIDCorver()
    if entity_type == "minutes":
        from services.minutes.utils.get.cover import MeetingMinutesIDCorver
        return MeetingMinutesIDCorver()
    from services.files.utils.get.files_id import FileID
    return FileID()


def decode_entity_id(ip: str, entity_type: str, raw_id: str) -> UUID:
    """A kliens az entitás saját (titkosított) azonosítóját adja meg; a sprint azonosítója sima UUID."""
    if entity_type in ("task", "minutes", "file"):
        return _cover(entity_type).decode(raw_id)
    if entity_type == "sprint":
        try:
            return UUID(raw_id)
        except ValueError:
            raise ValidationError(ip=ip, message="A sprint azonosítója nem érvényes UUID.", extra={})
    raise ValidationError(ip=ip, message=f"Ismeretlen entitás típus: {entity_type}.", extra={})


def encode_entity_id(entity_type: str, entity_id: UUID) -> str:
    if entity_type in ("task", "minutes", "file"):
        return _cover(entity_type).encode(entity_id)
    return str(entity_id)


def _labels(Session: OrmSession, entity_type: str, ids: list[UUID], group_id: UUID | None) -> dict[UUID, str]:
    """Az élő (nem törölt) entitások címkéi; `group_id` megadva csak az adott csoport entitásai."""
    if entity_type == "task":
        query = select(Task.id, Task.issue_key, Task.summary, Task.group_id).where(Task.id.in_(ids))
        return {r.id: f"{r.issue_key}: {r.summary}" for r in Session.execute(query).all()
                if group_id is None or r.group_id == group_id}
    if entity_type == "sprint":
        query = select(TaskSprintModel.id, TaskSprintModel.sprint_name, TaskSprintModel.group_id).where(
            TaskSprintModel.id.in_(ids))
        return {r.id: r.sprint_name for r in Session.execute(query).all() if group_id is None or r.group_id == group_id}
    if entity_type == "minutes":
        query = select(MeetingMinutes.id, MeetingMinutes.subject, MeetingMinutes.group_id).where(
            MeetingMinutes.id.in_(ids), MeetingMinutes.deleted_at.is_(None))
        return {r.id: r.subject for r in Session.execute(query).all() if group_id is None or r.group_id == group_id}
    query = select(Files.id, Files.original_name, Files.scope, Files.group_id).where(
        Files.id.in_(ids), Files.deleted_at.is_(None))
    return {r.id: r.original_name for r in Session.execute(query).all()
            if r.scope == "group" and (group_id is None or r.group_id == group_id)}


class ResolvePostLinks():
    """
    Ellenőrzi a kapcsolatokat: csoportos bejegyzéshez csak ugyanazon csoport élő entitása kapcsolható
    (globális bejegyzés a csoportadatok kiszivárgása miatt nem kaphat kapcsolatot). Hiányzó vagy más
    csoporthoz tartozó entitásra ugyanaz a 404 érkezik, hogy ne lehessen létezést tapogatni.
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, links: list[tuple[str, UUID]], is_global: bool, group_id: UUID | None,
    ) -> list[tuple[str, UUID]]:
        unique = list(dict.fromkeys(links))
        if not unique:
            return []
        if is_global or group_id is None:
            raise ValidationError(ip=ip, message="Csak csoportos bejegyzéshez adható kapcsolt entitás.", extra={})
        if len(unique) > MAX_LINKS_PER_POST:
            raise ValidationError(
                ip=ip, message=f"Egy bejegyzéshez legfeljebb {MAX_LINKS_PER_POST} kapcsolat adható.", extra={})
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    for entity_type in ENTITY_TYPES:
                        ids = [i for t, i in unique if t == entity_type]
                        if ids and set(ids) != set(_labels(Session, entity_type, ids, group_id)):
                            raise RecordNotFoundError(
                                ip=ip, message="Egy vagy több kapcsolt entitás nem található ebben a csoportban.", extra={})
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a kapcsolatok ellenőrzésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        return unique


class SetPostLinks():
    """A bejegyzés kapcsolatainak cseréje. True, ha a készlet változott."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, links: list[tuple[str, UUID]], created_by: UUID | None,
    ) -> bool:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    existing = {(r.entity_type, r.entity_id): r for r in Session.scalars(
                        select(PostLink).where(PostLink.post_id == post_id))}
                    wanted = set(links)
                    if set(existing) == wanted:
                        return False
                    for key, row in existing.items():
                        if key not in wanted:
                            Session.delete(row)
                    for entity_type, entity_id in wanted - set(existing):
                        Session.add(PostLink(
                            post_id=post_id, entity_type=entity_type, entity_id=entity_id, created_by=created_by))
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a kapcsolatok mentésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class GetPostLinks():
    """A bejegyzés kapcsolatai címkével; a megszűnt (törölt) entitások kimaradnak."""
    def __new__(cls, ip: str, post_id: UUID, group_id: UUID | None) -> list[LinkItem]:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    rows = Session.scalars(
                        select(PostLink).where(PostLink.post_id == post_id).order_by(PostLink.created_at)).all()
                    items: list[LinkItem] = []
                    for entity_type in ENTITY_TYPES:
                        ids = [r.entity_id for r in rows if r.entity_type == entity_type]
                        if not ids:
                            continue
                        labels = _labels(Session, entity_type, ids, group_id)
                        items.extend(LinkItem(entity_type, i, labels[i]) for i in ids if i in labels)
                    return items
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a kapcsolatok lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
