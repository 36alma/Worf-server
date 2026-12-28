"""A kereső belépési pontjai: szabad szöveges keresés és hasonló elemek keresése.

Más backend-funkció is hívhatja őket: a `SearchCaller` mondja meg, kinek a nevében (és milyen OAuth-scope-okkal)
keresünk, a jogosultságot innentől a kereső intézi.

A keresett szöveg személyes adat lehet, ezért nem naplózzuk - a hibaüzenetekbe sem kerülhet, mert az adatbázis
hibaszövege a teljes lekérdezést tartalmazza."""
from collections.abc import Callable, Iterable
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, case, func, literal, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, RecordNotFoundError, ValidationError
from db.session import SessionLocal
from models import Files
from services.files.access_control import viewable_folder_ids
from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.post.utils.get.post_id_cover import PostIDCover
from services.search.access import FILE, KINDS, MINUTES, POST, TASK, LoadAccess, SearchAccess, SearchCaller
from services.search.engine import (
    Branch,
    ExactBranches,
    FuzzyBranches,
    IsKeyLike,
    MatchGroups,
    Page,
    PrepareSession,
    RunBranches,
    TITLE_SIMILARITY,
    TitleShare,
)
from services.search.render import RenderHits
from services.search.sources import OWN, BuildSources, SearchFilters, Source
from services.search.text import IsSearchable, ParseTokens, TitleTokens, Token
from services.task.utils.get.cover import TaskIDCorver

# Ennél kevesebb pontos találatnál a hasonlóan írt címek is bekerülnek a lista végére.
FUZZY_BELOW = 3
QUERY_CANCELED = "57014"


def DecodeID(ip: str, kind: str, value: str) -> UUID:
    """A típus átlátszatlan azonosítójából a belső azonosító. Érvénytelen értékre 422."""
    decoders: dict[str, Callable[[str], UUID]] = {
        TASK: TaskIDCorver().decode,
        POST: lambda encoded: PostIDCover().decode(ip=ip, post_id_encrypted=encoded),
        MINUTES: MeetingMinutesIDCorver().decode,
        FILE: FileID().decode,
    }
    try:
        return decoders.get(kind, GroupID().decode)(value.strip())
    except Exception:
        raise ValidationError(ip=ip, message="Az azonosító nem érvényes.", extra={"type": kind})


def _run(ip: str, work: Callable[[OrmSession], dict[str, Any]]) -> dict[str, Any]:
    """Egyetlen, időkorlátos tranzakció. A hibából csak a kódja kerül a naplóba, a lekérdezés szövege nem."""
    try:
        with SessionLocal() as Session:
            with Session.begin():
                PrepareSession(Session)
                return work(Session)
    except SQLAlchemyError as exc:
        code = getattr(getattr(exc, "orig", None), "pgcode", None)
        extra = {"error_type": type(exc).__name__, "pgcode": str(code)}
        if code == QUERY_CANCELED:
            raise DatabaseError(
                ip=ip, message="A keresés túllépte az időkorlátot.", extra=extra, client_code=503,
                client_message="Search timed out.")
        raise DatabaseError(ip=ip, message="Hiba a keresés futtatásakor.", extra=extra)


def _normalize(Session: OrmSession, text: str) -> str:
    return str(Session.execute(select(func.worf_search_norm(text))).scalar_one())


def _response(
    page: Page, results: list[dict[str, Any]], limit: int, offset: int, fuzzy: bool = False,
) -> dict[str, Any]:
    return {
        "total": page.total, "counts": page.counts, "fuzzy": fuzzy, "limit": limit, "offset": offset,
        "results": results,
    }


def _find(
    Session: OrmSession, access: SearchAccess, sources: list[Source], query: str, tokens: list[Token],
    limit: int, offset: int,
) -> tuple[Page, bool]:
    """Pontos egyezések, és ha alig van, utánuk a hasonlóan írt címek. A második érték jelzi, ha ilyen is van."""
    unique = tuple(dict.fromkeys(tokens))
    matches = {} if IsKeyLike(query) else MatchGroups(tokens, access.groups)
    branches = ExactBranches(sources, unique, matches, query)
    page = RunBranches(Session, branches, limit, offset)
    if page.total >= FUZZY_BELOW:
        return page, False
    exact = RunBranches(Session, branches, FUZZY_BELOW, 0) if page.total else page
    similar = RunBranches(
        Session, FuzzyBranches(sources, unique, matches), offset + limit, 0,
        exclude=[hit.item_id for hit in exact.hits])
    counts = {kind: exact.counts.get(kind, 0) + similar.counts.get(kind, 0) for kind in {*exact.counts, *similar.counts}}
    return Page(hits=(exact.hits + similar.hits)[offset:offset + limit], counts=counts), similar.total > 0


def SearchAll(
    ip: str, caller: SearchCaller, query: str, filters: SearchFilters, limit: int = 20, offset: int = 0,
) -> dict[str, Any]:
    """Keresés a hívó által látható tartalomban, csoportokon átívelően, relevancia szerint rendezve."""
    query = query.replace("\0", " ")  # NUL karaktert a Postgres nem fogad el

    def work(Session: OrmSession) -> dict[str, Any]:
        tokens = ParseTokens(_normalize(Session, query))
        if not IsSearchable(tokens):
            return _response(Page(), [], limit, offset)
        access = LoadAccess(Session, caller)
        page, fuzzy = _find(Session, access, BuildSources(access, filters), query, tokens, limit, offset)
        return _response(page, RenderHits(Session, access, page.hits, tokens), limit, offset, fuzzy)

    return _run(ip, work)


def _bonus(condition: ColumnElement[bool]) -> ColumnElement[float]:
    return case((condition, 0.05), else_=0.0)


def _similar_branches(
    sources: Iterable[Source], item_id: UUID, title: str, tokens: list[Token], group_id: UUID | None,
    file_affinity: ColumnElement[float],
) -> list[Any]:
    """Hasonló cím: a címek egészének hasonlósága és a közös jellemző szavak aránya, kis előnnyel az azonos
    csoportban (fájlnál az azonos mappában, azonos típussal) lévőknek."""
    branches: list[Any] = []
    for source in sources:
        if source.title is None:
            continue
        likeness, share = func.similarity(source.title, title), TitleShare(source.title, tokens)
        score = 0.55 * likeness + 0.30 * share
        if group_id is not None:
            score = score + _bonus(source.in_groups([group_id]))
        if source.kind == FILE:
            score = score + file_affinity
        candidates = or_(
            source.title.bool_op("%")(title), *(source.title.contains(token.stem, autoescape=True) for token in tokens))
        branches.append(Branch(
            source, score, candidates, or_(likeness >= TITLE_SIMILARITY, share >= 0.5), source.item_id != item_id))
    return branches


def _origin(Session: OrmSession, access: SearchAccess, kind: str, item_id: UUID) -> tuple[str, UUID | None] | None:
    """A kiinduló elem normalizált címe és (a hívó saját) csoportja - csak akkor, ha a hívó láthatja."""
    everything = SearchFilters(kinds=frozenset({kind}), include_archived=True)
    for source in BuildSources(access, everything):
        if source.part != OWN or source.title is None:
            continue
        group_id = literal(None) if source.group_id is None else source.group_id
        row = Session.execute(
            select(source.title, group_id).select_from(source.tables)
            .where(*source.visible, source.item_id == item_id)).tuples().first()
        if row is not None:
            return row[0], row[1] if row[1] in access.groups else None
    return None


def _file_title(Session: OrmSession, access: SearchAccess, item_id: UUID) -> tuple[str, ColumnElement[float]]:
    """A fájlnév kiterjesztés nélkül (különben minden PDF hasonlítana egymásra), és az azonos típusú, illetve az azonos
    (a hívónak is látható) mappában lévő fájlok előnye."""
    visible_folder = case((Files.folder_id.in_(viewable_folder_ids(access.user_id)), Files.folder_id))
    name, folder_id, mime_type = Session.execute(
        select(Files.original_name, visible_folder, Files.mime_type).where(Files.id == item_id)).tuples().one()
    affinity: ColumnElement[float] = literal(0.0)
    if folder_id:
        affinity = affinity + _bonus(Files.folder_id == folder_id)
    if mime_type:
        affinity = affinity + _bonus(Files.mime_type == mime_type)
    stem, dot, extension = name.rpartition(".")
    title = stem if dot and stem and len(extension) <= 8 else name
    return _normalize(Session, title), affinity


def FindSimilar(
    ip: str, caller: SearchCaller, kind: str, item_id: UUID, kinds: Iterable[str] | None = None, limit: int = 10,
) -> dict[str, Any]:
    """Egy meglévő elemhez hasonló című elemek. `kinds`: miben keressen (alapból a kiinduló elem típusában). Ha a
    hívó a kiinduló elemet nem láthatja, a válasz ugyanaz a 404, mint amikor nem is létezik."""
    def work(Session: OrmSession) -> dict[str, Any]:
        access = LoadAccess(Session, caller)
        origin = _origin(Session, access, kind, item_id)
        if origin is None:
            raise RecordNotFoundError(ip=ip, message="A kiinduló elem nem található.", extra={"type": kind})
        title, group_id = origin
        affinity: ColumnElement[float] = literal(0.0)
        if kind == FILE:
            title, affinity = _file_title(Session, access, item_id)
        tokens = TitleTokens(title)
        if not tokens:
            return _response(Page(), [], limit, 0)
        sources = BuildSources(access, SearchFilters(kinds=frozenset(kinds or (kind,)) & frozenset(KINDS)))
        page = RunBranches(Session, _similar_branches(sources, item_id, title, tokens, group_id, affinity), limit, 0)
        return _response(page, RenderHits(Session, access, page.hits, tokens), limit, 0)

    return _run(ip, work)
