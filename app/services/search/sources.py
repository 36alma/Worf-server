"""Miben keresünk, és az adott forrásból mit láthat a hívó.

Egy forrás (`Source`) egy tábla kereshető szövege. A `visible` MINDIG a teljes hozzáférési szabályt tartalmazza
(csoportjog, vázlat, kuka, fájlmegosztás...), a kereső pedig csak további feltételekkel szűkítheti: új forrásnál ezt
a szabályt kell ide átvezetni a megfelelő olvasó végpontból."""
import datetime
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, DateTime, FromClause, Text, and_, cast, false, join, literal_column, or_, true
from sqlalchemy.dialects.postgresql import TSVECTOR

from db.base import Base
from models import (
    Files,
    MeetingAgendaItem,
    MeetingMinutes,
    MeetingMinutesStatus,
    groups_model,
    post_model,
    task_comment_model,
    task_model,
)
from models.post.post_status import PostStatus
from services.files.access_control import files_of_groups, viewable_file_condition
from services.search.access import COMMENT, FILE, GROUP, MINUTES, POST, TASK, SearchAccess

Groups = groups_model.Groups
Post = post_model.Post
Task = task_model.Task
TaskComment = task_comment_model.TaskComment

# Hol volt az egyezés: a találat saját szövegében, egy kommentjében vagy egy napirendi pontjában.
OWN, AGENDA = "own", "agenda"
AUTHOR_ONLY_STATUSES = (PostStatus.DRAFT.value, PostStatus.PENDING_REVIEW.value, PostStatus.SCHEDULED.value)


@dataclass(frozen=True)
class SearchFilters:
    """A kérés szűrői. A `group_ids` None = nincs csoportszűrés (az üres halmaz viszont semmit sem enged át)."""
    kinds: frozenset[str]
    group_ids: frozenset[UUID] | None = None
    date_from: datetime.datetime | None = None
    date_to: datetime.datetime | None = None
    mine: bool = False
    include_archived: bool = False


@dataclass(frozen=True)
class Source:
    """Egy kereshető forrás. A `group_id` None, ha a csoportnév szerinti pontozás itt nem értelmezhető."""
    kind: str
    part: str
    tables: FromClause
    vector: ColumnElement[Any]
    title: ColumnElement[Any] | None
    item_id: ColumnElement[Any]
    part_id: ColumnElement[Any]
    changed_at: ColumnElement[Any]
    mine: ColumnElement[bool]
    visible: tuple[ColumnElement[bool], ...]
    group_id: ColumnElement[Any] | None = None
    exact_key: ColumnElement[Any] | None = None

    def in_groups(self, group_ids: Collection[UUID]) -> ColumnElement[bool]:
        """A megadott csoportokhoz tartozó sorok. Egy fájl azokhoz is tartozik, amelyekkel megosztották."""
        if self.kind == FILE:
            return files_of_groups(group_ids)
        return false() if self.group_id is None else self.group_id.in_(group_ids)


def _vector(model: type[Base]) -> ColumnElement[Any]:
    """A migrációban generált keresőoszlop; a modellekben szándékosan nincs benne."""
    return literal_column(f"{model.__tablename__}.search_tsv", TSVECTOR)


def _title(model: type[Base]) -> ColumnElement[Any]:
    return literal_column(f"{model.__tablename__}.search_title", Text)


def _filtered(
    filters: SearchFilters, mine: ColumnElement[bool], changed_at: ColumnElement[Any],
) -> tuple[ColumnElement[bool], ...]:
    conditions: list[ColumnElement[bool]] = []
    if filters.mine:
        conditions.append(mine)
    if filters.date_from is not None:
        conditions.append(changed_at >= filters.date_from)
    if filters.date_to is not None:
        conditions.append(changed_at <= filters.date_to)
    return tuple(conditions)


def _wanted_groups(access: SearchAccess, filters: SearchFilters) -> frozenset[UUID] | None:
    """A kért csoportok közül a hívó sajátjai. Idegen csoportra szűrve a neki megosztott fájl vagy a globális poszt
    sem jön vissza: abból kiderülne, melyik csoporthoz tartozik."""
    return None if filters.group_ids is None else filters.group_ids.intersection(access.groups)


def _allowed_groups(access: SearchAccess, filters: SearchFilters, source: str) -> frozenset[UUID]:
    wanted = _wanted_groups(access, filters)
    return access.readable[source] if wanted is None else access.readable[source] & wanted


def _task(access: SearchAccess, filters: SearchFilters) -> Source | None:
    groups = _allowed_groups(access, filters, TASK)
    if not groups:
        return None
    mine = or_(Task.assignee_id == access.user_id, Task.reporter_id == access.user_id)
    return Source(
        kind=TASK, part=OWN, tables=Task.__table__, vector=_vector(Task), title=_title(Task),
        item_id=Task.id.expression, part_id=Task.id.expression, changed_at=Task.updated_at.expression, mine=mine,
        visible=(Task.group_id.in_(groups), *_task_state(filters), *_filtered(filters, mine, Task.updated_at.expression)),
        group_id=Task.group_id.expression, exact_key=Task.issue_key.expression)


def _task_state(filters: SearchFilters) -> tuple[ColumnElement[bool], ...]:
    return () if filters.include_archived else (Task.is_archived.is_(False),)


def _task_comment(access: SearchAccess, filters: SearchFilters) -> Source | None:
    groups = _allowed_groups(access, filters, COMMENT)
    if not groups:
        return None
    mine = or_(
        TaskComment.author_id == access.user_id, Task.assignee_id == access.user_id,
        Task.reporter_id == access.user_id)
    return Source(
        kind=TASK, part=COMMENT, tables=join(TaskComment, Task, Task.id == TaskComment.task_id),
        vector=_vector(TaskComment), title=None,
        item_id=Task.id.expression, part_id=TaskComment.id.expression, changed_at=Task.updated_at.expression, mine=mine,
        visible=(Task.group_id.in_(groups), *_task_state(filters), *_filtered(filters, mine, Task.updated_at.expression)),
        group_id=Task.group_id.expression)


def _post_state(access: SearchAccess, filters: SearchFilters) -> tuple[ColumnElement[bool], ...]:
    """A poszt-panel láthatósági szabálya: az élő publikált mindenkié, a vázlat, az időzített, a jóváhagyásra
    váró és (kérésre) az archivált csak a szerzőé; a lejárt akkor is rejtett, ha az ütemező még nem archiválta."""
    author_only = (*AUTHOR_ONLY_STATUSES, PostStatus.ARCHIVED.value) if filters.include_archived else AUTHOR_ONLY_STATUSES
    now = datetime.datetime.now(datetime.timezone.utc)
    return (
        Post.deleted_at.is_(None),
        or_(
            and_(Post.status == PostStatus.PUBLISHED.value, or_(Post.expires_at.is_(None), Post.expires_at > now)),
            and_(Post.status.in_(author_only), Post.author_id == access.user_id)),
    )


def _group_post(access: SearchAccess, filters: SearchFilters) -> Source | None:
    groups = _allowed_groups(access, filters, POST)
    if not groups:
        return None
    return _post(access, filters, (Post.is_global.is_(False), Post.group_id.in_(groups)), Post.group_id.expression)


def _global_post(access: SearchAccess, filters: SearchFilters) -> Source | None:
    if not access.global_posts:
        return None
    scope: tuple[ColumnElement[bool], ...] = (Post.is_global.is_(True),)
    wanted = _wanted_groups(access, filters)
    if wanted is not None:
        scope += (Post.group_id.in_(wanted),)
    return _post(access, filters, scope, None)


def _post(
    access: SearchAccess, filters: SearchFilters, scope: tuple[ColumnElement[bool], ...],
    group_id: ColumnElement[Any] | None,
) -> Source:
    mine = Post.author_id == access.user_id
    return Source(
        kind=POST, part=OWN, tables=Post.__table__, vector=_vector(Post), title=_title(Post),
        item_id=Post.id.expression, part_id=Post.id.expression, changed_at=Post.updated_at.expression, mine=mine,
        visible=(*scope, *_post_state(access, filters), *_filtered(filters, mine, Post.updated_at.expression)),
        group_id=group_id)


def _minutes_state(filters: SearchFilters) -> tuple[ColumnElement[bool], ...]:
    """Alapból csak az aktuális jegyzőkönyvek: az archivált és az újabb verzióval leváltott sorok kérésre jönnek."""
    alive = (MeetingMinutes.deleted_at.is_(None),)
    if filters.include_archived:
        return alive
    return (*alive, MeetingMinutes.archived_at.is_(None), MeetingMinutes.status != MeetingMinutesStatus.ARCHIVED)


def _minutes(access: SearchAccess, filters: SearchFilters) -> Source | None:
    groups = _allowed_groups(access, filters, MINUTES)
    if not groups:
        return None
    changed_at = MeetingMinutes.updated_at.expression
    mine = MeetingMinutes.minute_taker_id == access.user_id
    return Source(
        kind=MINUTES, part=OWN, tables=MeetingMinutes.__table__, vector=_vector(MeetingMinutes),
        title=_title(MeetingMinutes), item_id=MeetingMinutes.id.expression, part_id=MeetingMinutes.id.expression,
        changed_at=changed_at, mine=mine,
        visible=(MeetingMinutes.group_id.in_(groups), *_minutes_state(filters), *_filtered(filters, mine, changed_at)),
        group_id=MeetingMinutes.group_id.expression)


def _agenda_item(access: SearchAccess, filters: SearchFilters) -> Source | None:
    groups = _allowed_groups(access, filters, MINUTES)
    if not groups:
        return None
    changed_at = MeetingMinutes.updated_at.expression
    mine = MeetingMinutes.minute_taker_id == access.user_id
    return Source(
        kind=MINUTES, part=AGENDA,
        tables=join(MeetingAgendaItem, MeetingMinutes, MeetingMinutes.id == MeetingAgendaItem.minutes_id),
        vector=_vector(MeetingAgendaItem), title=None,
        item_id=MeetingMinutes.id.expression, part_id=MeetingAgendaItem.id.expression, changed_at=changed_at, mine=mine,
        visible=(MeetingMinutes.group_id.in_(groups), *_minutes_state(filters), *_filtered(filters, mine, changed_at)),
        group_id=MeetingMinutes.group_id.expression)


def _file(access: SearchAccess, filters: SearchFilters) -> Source | None:
    """Fájl csak a NEVE alapján: a tartalmát a kereső szándékosan nem nyitja meg."""
    if not access.files:
        return None
    changed_at = cast(Files.uploaded_at, DateTime(timezone=True))
    mine = Files.owner_id == access.user_id
    wanted = _wanted_groups(access, filters)
    return Source(
        kind=FILE, part=OWN, tables=Files.__table__, vector=_vector(Files), title=_title(Files),
        item_id=Files.id.expression, part_id=Files.id.expression, changed_at=changed_at, mine=mine,
        visible=(
            Files.deleted_at.is_(None), viewable_file_condition(access.user_id),
            true() if wanted is None else files_of_groups(wanted), *_filtered(filters, mine, changed_at)),
        group_id=Files.group_id.expression)


def _group(access: SearchAccess, filters: SearchFilters) -> Source | None:
    wanted = _wanted_groups(access, filters)
    groups = frozenset(access.groups) if wanted is None else wanted
    if not access.own_groups or not groups:
        return None
    changed_at = Groups.created_at.expression
    mine = true()
    return Source(
        kind=GROUP, part=OWN, tables=Groups.__table__, vector=_vector(Groups), title=_title(Groups),
        item_id=Groups.id.expression, part_id=Groups.id.expression, changed_at=changed_at, mine=mine,
        visible=(Groups.id.in_(groups), *_filtered(filters, mine, changed_at)))


_BUILDERS: dict[str, tuple[Callable[[SearchAccess, SearchFilters], Source | None], ...]] = {
    TASK: (_task, _task_comment),
    POST: (_group_post, _global_post),
    MINUTES: (_minutes, _agenda_item),
    FILE: (_file,),
    GROUP: (_group,),
}


def BuildSources(access: SearchAccess, filters: SearchFilters) -> list[Source]:
    """A kért típusok forrásai, de csak azok, amelyekből a hívó egyáltalán láthat valamit."""
    sources = [build(access, filters) for kind, builders in _BUILDERS.items() if kind in filters.kinds for build in builders]
    return [source for source in sources if source is not None]
