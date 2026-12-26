"""A találatok megjelenítendő adatai: cím, szövegrészlet, kiemelés, csoport, típusfüggő mezők.

Csak az aktuális oldal elemeit tölti be, és csak olyan azonosítókat kap, amelyeket a kereső láthatósági szűrője már
átengedett: jogosultságot itt a mappára és a csoportnévre kell még nézni, mert ezek a találat MELLÉ kerülnek."""
import datetime
import hmac
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session as OrmSession

from core import config
from models import (
    Files,
    Folders,
    MeetingAgendaItem,
    MeetingMinutes,
    groups_model,
    post_model,
    task_comment_model,
    task_model,
)
from services.files.access_control import viewable_folder_ids
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.post.utils.get.post_id_cover import PostIDCover
from services.search.access import COMMENT, FILE, GROUP, MINUTES, POST, TASK, SearchAccess
from services.search.engine import Hit
from services.search.sources import AGENDA, OWN
from services.search.text import Highlight, MakeSnippet, Shorten, Token
from services.task.utils.get.cover import TaskIDCorver
from utils.isoutc import IsoUtc

Groups = groups_model.Groups
Post = post_model.Post
Task = task_model.Task
TaskComment = task_comment_model.TaskComment

# Külön, származtatott kulcs: a listakulcsból így sem az azonosító, sem a JWT-titok nem következtethető ki.
_KEY_SECRET = hmac.digest(config.AUTH_JWT_SECRET.encode(), b"worf.search.result-key", "sha256")


@dataclass(frozen=True)
class Details:
    title: str
    updated_at: datetime.datetime
    body: str | None = None
    group_id: UUID | None = None
    extra: dict[str, Any] = field(default_factory=lambda: dict[str, Any]())


def EncodeID(kind: str, item_id: UUID) -> str:
    """A típus saját, átlátszatlan azonosítója: ugyanaz, amit a többi végpont is vár."""
    if kind == TASK:
        return TaskIDCorver().encode(item_id)
    if kind == POST:
        return PostIDCover().encode(item_id)
    if kind == MINUTES:
        return MeetingMinutesIDCorver().encode(item_id)
    if kind == FILE:
        return FileID().encode(item_id)
    return GroupID().encode(item_id)


def StableKey(kind: str, item_id: UUID) -> str:
    """Állandó listakulcs a frontendnek: a titkosított `id` minden válaszban más, erre nem alkalmas."""
    return hmac.digest(_KEY_SECRET, f"{kind}:{item_id}".encode(), "sha256").hex()[:24]


def _plain(column: Any) -> ColumnElement[Any]:
    """HTML-tagek nélküli szöveg, legfeljebb annyi, amennyit az index is lát belőle."""
    return func.left(func.regexp_replace(column, "</?[A-Za-z][^>]*>", " ", "g"), 100000)


def _load_tasks(Session: OrmSession, ids: Sequence[UUID]) -> dict[UUID, Details]:
    rows = Session.execute(
        select(
            Task.id, Task.summary, _plain(Task.description), Task.group_id, Task.updated_at, Task.issue_key,
            Task.status, Task.priority, Task.task_type, Task.due_at, Task.is_archived,
        ).where(Task.id.in_(ids))).tuples()
    return {
        item_id: Details(title=title, body=body, group_id=group_id, updated_at=updated_at, extra={
            "issue_key": issue_key, "status": status.value, "priority": priority.value, "task_type": task_type.value,
            "due_at": IsoUtc(due_at) if due_at else None, "is_archived": archived})
        for item_id, title, body, group_id, updated_at, issue_key, status, priority, task_type, due_at, archived in rows
    }


def _load_posts(Session: OrmSession, ids: Sequence[UUID]) -> dict[UUID, Details]:
    rows = Session.execute(
        select(Post.id, Post.title, _plain(Post.content), Post.group_id, Post.updated_at, Post.status, Post.is_global)
        .where(Post.id.in_(ids))).tuples()
    return {
        item_id: Details(title=title, body=body, group_id=group_id, updated_at=updated_at, extra={
            "status": status, "is_global": is_global})
        for item_id, title, body, group_id, updated_at, status, is_global in rows
    }


def _load_minutes(Session: OrmSession, ids: Sequence[UUID]) -> dict[UUID, Details]:
    minutes = MeetingMinutes
    rows = Session.execute(
        select(
            minutes.id, minutes.subject, minutes.location, minutes.group_id, minutes.updated_at, minutes.status,
            minutes.meeting_date, minutes.archived_at,
        ).where(minutes.id.in_(ids))).tuples()
    return {
        item_id: Details(title=title, body=location, group_id=group_id, updated_at=updated_at, extra={
            "status": status.value, "meeting_date": IsoUtc(meeting_date), "is_archived": archived_at is not None})
        for item_id, title, location, group_id, updated_at, status, meeting_date, archived_at in rows
    }


def _load_files(Session: OrmSession, ids: Sequence[UUID], user_id: UUID) -> dict[UUID, Details]:
    """A tartalmazó mappa csak akkor szerepel, ha a hívó a mappát is láthatja: egy közvetlenül megosztott fájl
    nem árulhatja el annak a mappának a nevét, amelyben a tulajdonosa tartja."""
    folder = and_(
        Folders.id == Files.folder_id, Folders.deleted_at.is_(None), Folders.id.in_(viewable_folder_ids(user_id)))
    rows = Session.execute(
        select(
            Files.id, Files.original_name, Files.group_id, Files.uploaded_at, Files.mime_type, Files.size_bytes,
            Files.scope, Files.owner_id, Files.thumbnail_status, Folders.id, Folders.name,
        ).outerjoin(Folders, folder).where(Files.id.in_(ids))).tuples()
    return {
        item_id: Details(title=name, group_id=group_id, updated_at=uploaded_at, extra={
            "mime_type": mime_type, "size_bytes": size, "scope": scope, "is_owner": owner_id == user_id,
            "has_thumbnail": thumbnail == "ready",
            "folder": {"id": FolderID().encode(folder_id), "name": folder_name} if folder_id else None})
        for (item_id, name, group_id, uploaded_at, mime_type, size, scope, owner_id, thumbnail,
             folder_id, folder_name) in rows
    }


def _load_groups(Session: OrmSession, ids: Sequence[UUID]) -> dict[UUID, Details]:
    rows = Session.execute(
        select(Groups.id, Groups.name, Groups.description, Groups.created_at).where(Groups.id.in_(ids))).tuples()
    return {
        item_id: Details(title=name, body=description, updated_at=created_at)
        for item_id, name, description, created_at in rows
    }


def _load_details(Session: OrmSession, access: SearchAccess, hits: Sequence[Hit]) -> dict[UUID, Details]:
    ids: dict[str, list[UUID]] = {}
    for hit in hits:
        ids.setdefault(hit.kind, []).append(hit.item_id)
    details: dict[UUID, Details] = {}
    if TASK in ids:
        details.update(_load_tasks(Session, ids[TASK]))
    if POST in ids:
        details.update(_load_posts(Session, ids[POST]))
    if MINUTES in ids:
        details.update(_load_minutes(Session, ids[MINUTES]))
    if FILE in ids:
        details.update(_load_files(Session, ids[FILE], access.user_id))
    if GROUP in ids:
        details.update(_load_groups(Session, ids[GROUP]))
    return details


def _load_parts(Session: OrmSession, hits: Sequence[Hit]) -> dict[UUID, str]:
    """Az egyező komment vagy napirendi pont szövege: a részlet ilyenkor ebből készül."""
    texts: dict[UUID, str] = {}
    comments = [hit.part_id for hit in hits if hit.part == COMMENT]
    if comments:
        texts.update(Session.execute(
            select(TaskComment.id, _plain(TaskComment.comment)).where(TaskComment.id.in_(comments))).tuples().all())
    agenda = [hit.part_id for hit in hits if hit.part == AGENDA]
    if agenda:
        rows = Session.execute(
            select(MeetingAgendaItem.id, MeetingAgendaItem.title, _plain(MeetingAgendaItem.content_html))
            .where(MeetingAgendaItem.id.in_(agenda))).tuples()
        texts.update({item_id: f"{title} – {content}" if content else title for item_id, title, content in rows})
    return texts


def _matched_in(hit: Hit, in_title: bool, in_snippet: bool) -> str:
    """Hol volt a legerősebb egyezés. Ha a saját szövegben egyik kiemelés sem látszik, az azonosító kód egyezett
    (feladatkulcs), vagy hasonlóság alapján került ide az elem, amit mindig a cím dönt el."""
    if hit.part != OWN:
        return hit.part
    return "content" if in_snippet and not in_title else "title"


def _render(hit: Hit, item: Details, access: SearchAccess, tokens: Sequence[Token], part_text: str | None) -> dict[str, Any]:
    title = Shorten(item.title)
    snippet = MakeSnippet(item.body if hit.part == OWN else part_text, tokens)
    title_marks = Highlight(title, tokens)
    snippet_marks = Highlight(snippet, tokens) if snippet else []
    group = access.groups.get(item.group_id) if item.group_id else None
    return {
        "type": hit.kind,
        "id": EncodeID(hit.kind, hit.item_id),
        "key": StableKey(hit.kind, hit.item_id),
        "title": title,
        "snippet": snippet,
        "highlights": {"title": title_marks, "snippet": snippet_marks},
        "matched_in": _matched_in(hit, bool(title_marks), bool(snippet_marks)),
        "group": {"id": GroupID().encode(item.group_id), "name": group.name} if group and item.group_id else None,
        "score": round(hit.score, 3),
        "updated_at": IsoUtc(item.updated_at),
        "extra": item.extra,
    }


def RenderHits(
    Session: OrmSession, access: SearchAccess, hits: Sequence[Hit], tokens: Sequence[Token],
) -> list[dict[str, Any]]:
    """A találatok a válasz formátumában, a sorrend megtartásával. A közben törölt elem kimarad."""
    details, parts = _load_details(Session, access, hits), _load_parts(Session, hits)
    return [
        _render(hit, details[hit.item_id], access, tokens, parts.get(hit.part_id))
        for hit in hits if hit.item_id in details
    ]
