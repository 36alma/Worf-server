"""A találatok lekérése: forrásonként egy-egy lekérdezés-ág, pontozás, összevonás és lapozás egyetlen SQL-ben.

A pontszám részei 1-re összegződnek, és csak a sorrendhez kellenek; a súlyok hangolható kezdőértékek."""
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import reduce
from operator import add
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CTE,
    ColumnElement,
    Float,
    Select,
    Text,
    Uuid,
    case,
    cast,
    extract,
    func,
    literal,
    literal_column,
    select,
    true,
    union_all,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, aggregate_order_by
from sqlalchemy.orm import Session as OrmSession

from services.search.access import GroupInfo
from services.search.sources import Source
from services.search.text import Token

WEIGHT_TITLE = 0.50
WEIGHT_GROUP = 0.20
WEIGHT_EXACT = 0.12
WEIGHT_FREQUENCY = 0.10
WEIGHT_FRESH = 0.06
WEIGHT_MINE = 0.02
# Ha a keresett szó CSAK a csoport nevével azonos, a csoport elemei kisebb előnyt kapnak.
GROUP_ONLY_BOOST = 0.05
# Ennyit ér a címben az a szó, amelyik csak a végződés nélküli alakkal egyezik.
STEM_SHARE = 0.8
FRESH_DAYS = 90
# Az elírás-tűrő találat pontja legfeljebb ennyi, így mindig a pontos egyezés alatt marad.
WEIGHT_FUZZY = 0.40
MIN_FUZZY_LENGTH = 4
MAX_GROUP_MATCHES = 6

TIME_LIMIT_MS = 5000
WORD_SIMILARITY = 0.45
TITLE_SIMILARITY = 0.3

_SIMPLE: ColumnElement[Any] = literal_column("'simple'::regconfig")


@dataclass(frozen=True)
class GroupMatch:
    """A csoportnévre is illő keresés: a csoport elemeiben már csak a maradék szavakat (`tokens`) keressük."""
    tokens: tuple[Token, ...]
    boost: float


@dataclass(frozen=True)
class Hit:
    """Egy találat: melyik elem, és azon belül hol volt a legjobb egyezés."""
    kind: str
    item_id: UUID
    part: str
    part_id: UUID
    score: float


@dataclass(frozen=True)
class Page:
    hits: list[Hit] = field(default_factory=lambda: list[Hit]())
    counts: dict[str, int] = field(default_factory=lambda: dict[str, int]())

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def PrepareSession(Session: OrmSession) -> None:
    """Csak erre a tranzakcióra érvényes beállítások: időkorlát (egy keresés ne foghassa le az adatbázist), a
    hasonlósági küszöbök, és JIT nélkül, mert a lekérdezés lefordítása tovább tartana, mint maga a keresés."""
    Session.execute(select(
        func.set_config("statement_timeout", str(TIME_LIMIT_MS), True),
        func.set_config("pg_trgm.word_similarity_threshold", str(WORD_SIMILARITY), True),
        func.set_config("pg_trgm.similarity_threshold", str(TITLE_SIMILARITY), True),
        func.set_config("jit", "off", True)))


def MatchGroups(tokens: Sequence[Token], groups: dict[UUID, GroupInfo]) -> dict[UUID, GroupMatch]:
    """Azok a csoportok, amelyeknek a nevére illik valamelyik keresett szó. A csoportnév minden szava legfeljebb egy
    keresett szót használ el: "admin admin" -> az Admin csoportban az "admin" szót keressük. A sokféle maradék
    lassú lekérdezést adna, ezért csak a legjobban illő néhány számít, a többi csoport sima keresést kap."""
    matches: dict[UUID, GroupMatch] = {}
    for group_id, group in groups.items():
        rest = list(tokens)
        for word in group.words:
            used = next((token for token in rest if token.is_prefix and word.startswith(token.stem)), None)
            if used is not None:
                rest.remove(used)
        if len(rest) < len(tokens):
            boost = WEIGHT_GROUP if rest else GROUP_ONLY_BOOST
            matches[group_id] = GroupMatch(tokens=tuple(dict.fromkeys(rest or tokens)), boost=boost)
    best = sorted(dict.fromkeys(matches.values()), key=lambda match: len(match.tokens))[:MAX_GROUP_MATCHES]
    return {group_id: match for group_id, match in matches.items() if match in best}


def _match_query(tokens: Iterable[Token]) -> ColumnElement[Any]:
    """Minden szónak szerepelnie kell, a legalább kétbetűseknél elég a szókezdet is."""
    terms = [f"{token.stem}:*" if token.is_prefix else token.typed for token in tokens]
    return func.to_tsquery(_SIMPLE, " & ".join(terms))


def _in_title(title: ColumnElement[Any], prefix: str, whole_word: bool = False) -> ColumnElement[bool]:
    return literal(" ").concat(title).concat(" ").like(f"% {prefix} %" if whole_word else f"% {prefix}%")


def TitleShare(title: ColumnElement[Any] | None, tokens: Sequence[Token]) -> ColumnElement[Any]:
    """A keresett szavak mekkora része van meg a címben (0-1)."""
    if title is None or not tokens:
        return literal(0.0)
    shares: list[ColumnElement[Any]] = [
        case(
            (_in_title(title, token.typed, whole_word=not token.is_prefix), 1.0),
            (_in_title(title, token.stem, whole_word=not token.is_prefix), STEM_SHARE),
            else_=0.0)
        for token in tokens
    ]
    return reduce(add, shares) / len(tokens)


def Branch(source: Source, score: ColumnElement[Any], *conditions: ColumnElement[bool]) -> Select[Any]:
    """Egy lekérdezés-ág. A forrás láthatósági szabálya mindig része, a feltételek csak szűkíthetik."""
    points: ColumnElement[float] = cast(func.least(score, 1.0), Float)
    return select(
        literal(source.kind).label("kind"),
        literal(source.part).label("part"),
        source.item_id.label("item_id"),
        source.part_id.label("part_id"),
        source.changed_at.label("changed_at"),
        points.label("score"),
    ).select_from(source.tables).where(*source.visible, *conditions)


def _score(source: Source, tokens: tuple[Token, ...], boost: float, query: ColumnElement[Any]) -> ColumnElement[Any]:
    words = func.to_tsquery(_SIMPLE, " & ".join(token.typed for token in tokens))
    age_days = func.greatest(extract("epoch", func.now() - source.changed_at), 0) / 86400
    return (
        WEIGHT_TITLE * TitleShare(source.title, tokens)
        + WEIGHT_EXACT * case((source.vector.bool_op("@@")(words), 1), else_=0)
        + WEIGHT_FREQUENCY * func.ts_rank_cd(source.vector, query, 32)
        + WEIGHT_FRESH * func.exp(-age_days / FRESH_DAYS)
        + WEIGHT_MINE * case((source.mine, 1), else_=0)
        + boost
    )


def _planned(
    source: Source, tokens: tuple[Token, ...], matches: dict[UUID, GroupMatch],
) -> list[tuple[GroupMatch, tuple[ColumnElement[bool], ...]]]:
    """Mit és hol keressünk egy forrásban: a teljes keresés mindenhol, plusz a csoportnévre illő csoportokban a
    maradék szavak. Ami mindkettőben megvan, az összevonáskor a jobb pontszámát kapja."""
    plans: list[tuple[GroupMatch, tuple[ColumnElement[bool], ...]]] = [(GroupMatch(tokens=tokens, boost=0.0), ())]
    if source.group_id is None:
        return plans
    for match in dict.fromkeys(matches.values()):
        group_ids = [group_id for group_id, candidate in matches.items() if candidate == match]
        plans.append((match, (source.in_groups(group_ids),)))
    return plans


def ExactBranches(
    sources: Sequence[Source], tokens: tuple[Token, ...], matches: dict[UUID, GroupMatch], raw_query: str,
) -> list[Select[Any]]:
    """Szókezdet-egyezések. A teljes feladatkulcsra ("ADM-12") rákeresve az a feladat kapja a legtöbb pontot."""
    branches: list[Select[Any]] = []
    key = raw_query.strip().lower()
    for source in sources:
        for match, conditions in _planned(source, tokens, matches):
            query = _match_query(match.tokens)
            score = _score(source, match.tokens, match.boost, query)
            if source.exact_key is not None:
                score = score + case((func.lower(source.exact_key) == key, 1.0), else_=0.0)
            branches.append(Branch(source, score, source.vector.bool_op("@@")(query), *conditions))
    return branches


def FuzzyBranches(
    sources: Sequence[Source], tokens: tuple[Token, ...], matches: dict[UUID, GroupMatch],
) -> list[Select[Any]]:
    """Hasonlóan írt címek (elgépelés), a trigram-index alapján."""
    branches: list[Select[Any]] = []
    for source in sources:
        if source.title is None:
            continue
        for match, conditions in _planned(source, tokens, matches):
            wanted = " ".join(token.typed for token in match.tokens)
            if len(wanted) < MIN_FUZZY_LENGTH:
                continue
            score = WEIGHT_FUZZY * func.word_similarity(wanted, source.title) + match.boost / 2
            branches.append(Branch(source, score, literal(wanted).bool_op("<%")(source.title), *conditions))
    return branches


def _merged(branches: Sequence[Select[Any]], exclude: Iterable[UUID]) -> CTE:
    """Elemenként egy sor, a legjobb egyezés pontjával: így a kommentek a feladatukhoz, a napirendi pontok a
    jegyzőkönyvükhöz kerülnek."""
    hits = union_all(*branches).cte("hits")
    best_first = (hits.c.score.desc(), hits.c.part_id)
    statement = select(
        hits.c.kind, hits.c.item_id,
        func.max(hits.c.score).label("score"),
        func.max(hits.c.changed_at).label("changed_at"),
        func.array_agg(aggregate_order_by(hits.c.part, *best_first), type_=ARRAY(Text))[1].label("part"),
        func.array_agg(aggregate_order_by(hits.c.part_id, *best_first), type_=ARRAY(Uuid))[1].label("part_id"),
    ).group_by(hits.c.kind, hits.c.item_id)
    excluded = list(exclude)
    if excluded:
        statement = statement.where(hits.c.item_id.not_in(excluded))
    return statement.cte("merged")


def RunBranches(
    Session: OrmSession, branches: Sequence[Select[Any]], limit: int, offset: int, exclude: Iterable[UUID] = (),
) -> Page:
    """Egy oldalnyi találat a típusonkénti darabszámokkal. A darabszám akkor is megjön, ha az oldal üres."""
    if not branches:
        return Page()
    merged = _merged(branches, exclude)
    per_kind = select(merged.c.kind, func.count().label("amount")).group_by(merged.c.kind).subquery()
    counts = select(func.jsonb_object_agg(per_kind.c.kind, per_kind.c.amount, type_=JSONB).label("counts")).subquery()
    page = select(merged).order_by(
        merged.c.score.desc(), merged.c.changed_at.desc(), merged.c.item_id).limit(limit).offset(offset).subquery()
    rows = Session.execute(
        select(counts.c.counts, page.c.kind, page.c.item_id, page.c.part, page.c.part_id, page.c.score)
        .select_from(counts.outerjoin(page, true()))
        .order_by(page.c.score.desc(), page.c.changed_at.desc(), page.c.item_id)
    ).tuples().all()
    return Page(
        counts=rows[0][0] or {},
        hits=[
            Hit(kind=kind, item_id=item_id, part=part, part_id=part_id, score=score)
            for _, kind, item_id, part, part_id, score in rows if item_id is not None
        ])


def IsKeyLike(raw_query: str) -> bool:
    """Feladatkulcsnak látszik ("ADM-12"): ilyenkor az "adm" nem az Admin csoport nevének az eleje."""
    return re.fullmatch(r"[^\W\d_]+-\d+", raw_query.strip()) is not None
