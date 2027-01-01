"""Saját audit nézet. Külön, csak olvasó kapcsolaton megy (worf_audit_reader), a `visible_events` nézetből."""
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine

from core import config


@lru_cache(maxsize=1)
def _engine() -> Engine:
    url = URL.create(
        "postgresql+psycopg2", username=config.AUDIT_READER_DB_USER or config.DB_USER,
        password=config.AUDIT_READER_DB_PASS or config.DB_PASS,
        host=config.DB_HOST, port=int(config.DB_PORT), database=config.DB_NAME)
    return create_engine(url, hide_parameters=True, pool_pre_ping=True, pool_size=2)


_OWN = text(
    "SELECT id::text AS id, occurred_at, category, action, outcome, actor_type, actor_subject::text AS actor_subject,"
    " target_type, target_id::text AS target_id, reason, changed_fields, count FROM audit.visible_events"
    " WHERE actor_subject = :subject OR target_id = :subject"
    " ORDER BY occurred_at DESC, id DESC LIMIT :limit OFFSET :offset")


_GROUP = text(
    "SELECT id::text AS id, occurred_at, action, outcome, actor_type, actor_subject::text AS actor_subject,"
    " target_type, target_id::text AS target_id, reason, changed_fields, count FROM audit.visible_events"
    " WHERE group_id = :group_id AND category = 'admin'"
    " AND (CAST(:action AS text) IS NULL OR action = :action)"
    " ORDER BY occurred_at DESC, id DESC LIMIT :limit OFFSET :offset")


def group_events(group_id: UUID, action: str | None, limit: int, offset: int) -> list[dict[str, Any]]:
    """A csoport `admin` kategóriájú eseményei. IP, belépés és megtagadott kérés nincs benne.

    A `actor_subject` és a felhasználó célpont `target_id` mezőjét a hívó cseréli névre, és nem adja tovább.
    """
    with _engine().connect() as connection:
        rows = connection.execute(_GROUP, {
            "group_id": str(group_id), "action": action, "limit": limit, "offset": offset}).mappings().all()
    return [dict(row) for row in rows]


def own_events(subject: UUID, limit: int, offset: int) -> list[dict[str, Any]]:
    """Ahol a user szereplő vagy célpont. Más személy azonosítója nem kerül a válaszba."""
    me = str(subject)
    with _engine().connect() as connection:
        rows = connection.execute(_OWN, {"subject": me, "limit": limit, "offset": offset}).mappings().all()
    result: list[dict[str, Any]] = []
    for row in rows:
        if row["actor_subject"] == me:
            actor = "self"
        elif row["actor_type"] == "user":
            actor = "other_user"
        else:
            actor = row["actor_type"]
        result.append({
            "id": row["id"], "occurred_at": row["occurred_at"], "category": row["category"],
            "action": row["action"], "outcome": row["outcome"], "actor": actor,
            "about_you": row["target_id"] == me, "target_type": row["target_type"],
            "reason": row["reason"], "changed_fields": row["changed_fields"], "count": row["count"]})
    return result
