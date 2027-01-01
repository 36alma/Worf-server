"""Helyi, korlátozott sor a be nem írható védekező eseményeknek. Az IP már titkosítva kerül bele."""
import base64
import datetime
import json
import threading
from typing import Any, cast
from uuid import UUID

import redis

from core import config, logger

_KEY = "audit:pending"
_LIMIT = 1000
_MAX_AGE = datetime.timedelta(hours=24)
_UUIDS = ("id", "actor_subject", "target_id", "group_id", "request_id", "event_id", "subject_id")
_BYTES = ("ip_commitment", "ip_sealed", "ip_hmac")


def _client() -> "redis.Redis":
    return redis.Redis(host=config.REDIS_HOST, port=int(config.REDIS_PORT), socket_timeout=2)


def _encode(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: (base64.b64encode(value).decode() if isinstance(value, bytes)
                  else str(value) if isinstance(value, UUID) else value) for key, value in row.items()}


def _decode(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    for key in _UUIDS:
        if row.get(key):
            row[key] = UUID(row[key])
    for key in _BYTES:
        if row.get(key):
            row[key] = base64.b64decode(row[key])
    return row


def push(event: dict[str, Any], ip_row: dict[str, Any] | None) -> None:
    item = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "event": _encode(event), "ip": _encode(ip_row)}
    try:
        pipeline = _client().pipeline()  # pyright: ignore[reportUnknownMemberType]
        pipeline.rpush(_KEY, json.dumps(item))
        pipeline.ltrim(_KEY, -_LIMIT, -1)
        pipeline.execute()
    except redis.RedisError as exc:
        logger.error(False, {"event": "AuditEventLost", "error_type": type(exc).__name__},
                     "Az audit esemény elveszett: a helyi sor sem érhető el.")


def drain() -> int:
    """A sor visszaírása. Az eredeti idő a `reported_at` mezőbe kerül; a 24 óránál régebbi elem kiesik."""
    from db.session import SessionLocal
    from services.audit.writer import write_rows

    client, written = _client(), 0
    now = datetime.datetime.now(datetime.timezone.utc)
    for _ in range(_LIMIT):
        raw = cast("bytes | None", client.lpop(_KEY))  # pyright: ignore[reportUnknownMemberType]
        if raw is None:
            break
        item = json.loads(raw)
        reported = datetime.datetime.fromisoformat(item["at"])
        if now - reported > _MAX_AGE:
            logger.error(False, {"event": "AuditEventExpired"}, "24 óránál régebbi, be nem írt audit esemény eldobva.")
            continue
        event, ip_row = _decode(item["event"]), _decode(item["ip"])
        assert event is not None
        event["reported_at"] = reported
        try:
            with SessionLocal() as db:
                write_rows(db, event, ip_row)
                db.commit()
        except Exception:
            client.lpush(_KEY, raw)
            raise
        written += 1
    return written


def start_drain_thread(interval: float = 60.0) -> None:
    def loop() -> None:
        while not stop.wait(interval):
            try:
                drain()
            except Exception as exc:  # noqa: BLE001 - a következő körben újra próbálja
                logger.error(False, {"event": "AuditDrainFailed", "error_type": type(exc).__name__},
                             "A helyi audit sor visszaírása nem sikerült.")

    stop = threading.Event()
    threading.Thread(target=loop, name="audit-drain", daemon=True).start()
