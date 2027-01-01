"""A pecsét bemenetének egyértelmű kódolása. A pecsételő és az ellenőrző közösen használja."""
import datetime
import hashlib
from collections.abc import Iterable, Sequence

from sqlalchemy import text
from sqlalchemy.engine import Connection

from audit_jobs.common import next_month

FORMAT_VERSION = 1

# Rögzített oszlopsorrend. Új oszlop új FORMAT_VERSION-t jelent.
_ROWS = text("""
    SELECT id::text, to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'), txid::text,
           category, action, outcome, actor_type, actor_subject::text, client_id, target_type, target_id::text,
           group_id::text, request_id::text, array_to_json(changed_fields)::text, reason, details::text,
           count::text, to_char(reported_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
           encode(ip_commitment, 'hex')
      FROM audit.events
     WHERE category = :category AND occurred_at >= :start AND occurred_at < :end
       AND txid >= CAST(:txid_from AS xid8) AND txid < CAST(:txid_to AS xid8)
     ORDER BY txid, id
""")


def _field(value: str | None) -> bytes:
    if value is None:
        return b"N"
    data = value.encode()
    return b"V" + len(data).to_bytes(4, "big") + data


def encode(values: Iterable[str | None]) -> bytes:
    return b"".join(_field(value) for value in values)


def bounds(month: datetime.date) -> dict[str, datetime.datetime]:
    utc = datetime.timezone.utc
    return {"start": datetime.datetime.combine(month, datetime.time(), utc),
            "end": datetime.datetime.combine(next_month(month), datetime.time(), utc)}


def digest(connection: Connection, category: str, month: datetime.date, txid_from: int, txid_to: int,
           previous: bytes) -> tuple[bytes, int]:
    """(lenyomat, sorok száma) a [txid_from, txid_to) tartományra."""
    rows: Sequence[Sequence[str | None]] = connection.execute(_ROWS, {
        "category": category, "txid_from": str(txid_from), "txid_to": str(txid_to), **bounds(month)}).all()
    state = hashlib.sha256(previous + encode((str(FORMAT_VERSION), category, month.isoformat())))
    for row in rows:
        state.update(encode(row))
    return state.digest(), len(rows)


def message(category: str, month: datetime.date, generation: int, seq: int, txid_from: int, txid_to: int,
            row_count: int, content: bytes, previous: bytes, is_final: bool, key_version: int) -> bytes:
    """Az aláírt üzenet."""
    return encode((category, month.isoformat(), str(generation), str(seq), str(txid_from), str(txid_to),
                   str(row_count), content.hex(), previous.hex(), str(int(is_final)), str(key_version)))
