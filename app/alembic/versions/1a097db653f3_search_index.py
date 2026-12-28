"""kereső: normalizált keresőoszlopok és indexek

Revision ID: 1a097db653f3
Revises: 14dd94afe9b7
Create Date: 2026-12-23 14:30:00.000000

A keresőoszlopokat (`search_tsv`, `search_title`) az adatbázis számolja (GENERATED ... STORED), ezért a mentési
kódhoz nem kell nyúlni, és az index nem avulhat el. Az ORM-modellekben szándékosan nincsenek benne: csak a
`services/search` használja őket, az autogenerate-et az `alembic/env.py` szűrője védi.

A szöveghossz-korlátok (`left(...)`) azért kellenek, mert a Postgres 1 MB fölötti tsvectort nem enged: nélkülük egy
nagyon hosszú poszt vagy leírás MENTÉSE bukna el a keresőoszlop miatt.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "1a097db653f3"
down_revision: Union[str, Sequence[str], None] = "14dd94afe9b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Kis- és nagybetű, ékezet és írásjel nélküli, szóközzel tagolt alak. Az `unaccent` önmagában csak STABLE, mert a
# szótára cserélhető; a szótár rögzítésével használható generált oszlopban. A séma-előtag a pg_restore miatt kell.
CREATE_NORM = r"""
CREATE FUNCTION public.worf_search_norm(value text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT btrim(regexp_replace(
        lower(public.unaccent('public.unaccent'::regdictionary, left(coalesce(value, ''), 100000))),
        '[^[:alnum:]]+', ' ', 'g'))
$$
"""

# HTML-ből sima szöveg: a tagek (a bennük lévő beágyazott képekkel együtt) és az entitások helyére szóköz kerül.
CREATE_PLAIN = r"""
CREATE FUNCTION public.worf_search_plain(value text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT regexp_replace(left(coalesce(value, ''), 20000000), '</?[A-Za-z][^>]*>|&[A-Za-z]+;|&#[0-9]+;', ' ', 'g')
$$
"""


def _norm(expression: str) -> str:
    return f"public.worf_search_norm({expression})"


def _weighted(weight: str, normalized: str) -> str:
    return f"setweight(to_tsvector('simple', {normalized}), '{weight}')"


def _body(column: str) -> str:
    return _norm(f"public.worf_search_plain({column})")


# Súlyok: A = cím, B = napirendi pont címe, C = leírás/tartalom, D = komment.
VECTORS: dict[str, str] = {
    "task": _weighted("A", _norm("issue_key || ' ' || summary")) + " || " + _weighted("C", _body("description")),
    "task_comment": _weighted("D", _body("comment")),
    "post": _weighted("A", _norm("left(title, 1000)")) + " || " + _weighted("C", _body("content")),
    "meeting_minutes": _weighted("A", _norm("subject")) + " || " + _weighted("C", _norm("location")),
    "meeting_agenda_item": _weighted("B", _norm("title")) + " || " + _weighted("C", _body("content_html")),
    "groups": _weighted("A", _norm("name")) + " || " + _weighted("C", _norm("description")),
    "files": _weighted("A", _norm("original_name")),
}

# A találat címe külön is kell: ebből jön a címpont, az elírás-tűrés és a "hasonló elemek" keresése.
TITLES: dict[str, str] = {
    "task": _norm("summary"),
    "post": _norm("left(title, 1000)"),
    "meeting_minutes": _norm("subject"),
    "groups": _norm("name"),
    "files": _norm("original_name"),
}


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
    op.execute(CREATE_NORM)
    op.execute(CREATE_PLAIN)
    for table, vector in VECTORS.items():
        columns = [f"ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ({vector}) STORED"]
        if table in TITLES:
            columns.append(f"ADD COLUMN search_title text GENERATED ALWAYS AS ({TITLES[table]}) STORED")
        # Egyetlen ALTER TABLE: a táblát így csak egyszer kell újraírni.
        op.execute(f"ALTER TABLE {table} " + ", ".join(columns))
        op.execute(f"CREATE INDEX ix_search_{table}_tsv ON {table} USING gin (search_tsv)")
        if table in TITLES:
            op.execute(f"CREATE INDEX ix_search_{table}_title ON {table} USING gin (search_title gin_trgm_ops)")


def downgrade() -> None:
    for table in reversed(list(VECTORS)):
        # Az indexek az oszlopokkal együtt törlődnek.
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS search_title, DROP COLUMN search_tsv")
    op.execute("DROP FUNCTION public.worf_search_plain(text)")
    op.execute("DROP FUNCTION public.worf_search_norm(text)")
    # Az `unaccent` és a `pg_trgm` kiegészítő marad: más is használhatja.
