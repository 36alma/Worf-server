"""Pecsételő: 15 percenként lezárja a már biztosan végleges sorokat (szerep: worf_sealer).

A határ nem az idő, hanem a tranzakció: a `pg_snapshot_xmin` alatti txid-k közül egy sem jelenhet meg később.
"""
import datetime
import os

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from audit_jobs import common, crypto, seals

_ZERO = bytes(32)


def _months(connection: Connection, category: str, current: datetime.date) -> list[datetime.date]:
    open_chains = connection.execute(text(
        "SELECT month FROM audit.seals WHERE category = :c GROUP BY month HAVING NOT bool_or(is_final)"),
        {"c": category}).scalars().all()
    unsealed = connection.execute(text(
        "SELECT DISTINCT date_trunc('month', occurred_at AT TIME ZONE 'UTC')::date FROM audit.events e"
        " WHERE category = :c AND NOT EXISTS (SELECT 1 FROM audit.seals s WHERE s.category = e.category"
        "   AND s.month = date_trunc('month', e.occurred_at AT TIME ZONE 'UTC')::date)"),
        {"c": category}).scalars().all()
    return sorted(set(open_chains) | set(unsealed) | {current})


def _seal_month(connection: Connection, category: str, month: datetime.date, xmin: int,
                now: datetime.datetime, private_key: str, key_version: int) -> None:
    last = connection.execute(text(
        "SELECT generation, seq, txid_to::text AS txid_to, digest, is_final FROM audit.seals"
        " WHERE category = :c AND month = :m ORDER BY generation DESC, seq DESC LIMIT 1"),
        {"c": category, "m": month}).first()
    if last is not None and last.is_final:
        return
    generation, seq, txid_from, previous = 1, 1, 0, _ZERO
    if last is not None:
        generation, seq, txid_from, previous = last.generation, last.seq + 1, int(last.txid_to), bytes(last.digest)
        if xmin < txid_from:
            # visszaállított adatbázis: a tranzakciószámláló újraindult, új lánc-generáció kell
            generation, seq, txid_from = generation + 1, 1, 0

    # Záró pecsét: a hónap vége előtt indult írásoknak mind le kellett zárulniuk.
    settled_after = seals.bounds(month)["end"] + datetime.timedelta(minutes=1)
    is_final = now > settled_after and bool(connection.execute(text(
        "SELECT EXISTS (SELECT 1 FROM audit.seals WHERE category = :c AND month = :m AND generation = :g"
        " AND created_at >= :after AND seal_txid < CAST(:xmin AS xid8))"),
        {"c": category, "m": month, "g": generation, "after": settled_after, "xmin": str(xmin)}).scalar())

    content, rows = seals.digest(connection, category, month, txid_from, xmin, previous)
    signature = crypto.sign(private_key, seals.message(
        category, month, generation, seq, txid_from, xmin, rows, content, previous, is_final, key_version))
    connection.execute(text(
        "INSERT INTO audit.seals (category, month, generation, seq, txid_from, txid_to, row_count, digest,"
        " prev_digest, is_final, signature, key_version) VALUES (:category, :month, :generation, :seq,"
        " CAST(:txid_from AS xid8), CAST(:txid_to AS xid8), :row_count, :digest, :prev_digest, :is_final,"
        " :signature, :key_version)"),
        {"category": category, "month": month, "generation": generation, "seq": seq, "txid_from": str(txid_from),
         "txid_to": str(xmin), "row_count": rows, "digest": content, "prev_digest": previous,
         "is_final": is_final, "signature": signature, "key_version": key_version})


def seal_once(db: Engine, private_key: str, key_version: int = 1) -> None:
    with db.connect() as connection:
        with connection.begin():
            now, xmin_text = connection.execute(text(
                "SELECT clock_timestamp(), pg_snapshot_xmin(pg_current_snapshot())::text")).one()
        for category in common.CATEGORIES:
            with connection.begin():
                for month in _months(connection, category, common.month_start(now)):
                    _seal_month(connection, category, month, int(xmin_text), now, private_key, key_version)


def main() -> None:
    db = common.engine()
    key = common.required("AUDIT_SEAL_KEY")
    version = int(os.environ.get("AUDIT_SEAL_KEY_VERSION", "1"))
    common.run_forever(lambda: seal_once(db, key, version), int(os.environ.get("AUDIT_SEAL_INTERVAL", "900")))


if __name__ == "__main__":
    main()
