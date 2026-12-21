"""Inbox-elemek olvasottá/olvasatlanná tétele, archiválása és törlése.

Minden UPDATE a hívó saját elemeire korlátozódik (`user_id = hívó`): egy idegen vagy nem létező azonosító
csendben nem módosít semmit (nincs 403/404, így az elemek létezése sem derül ki); a válasz a módosított darabszám."""
import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, CursorResult, update
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import NotificationInboxItem
from services.notifiers.inbox.cover import NotificationIDCorver

Item = NotificationInboxItem


def DecodeNotificationIDs(ip: str, raw_ids: list[str]) -> list[UUID]:
    cover = NotificationIDCorver()
    return list(dict.fromkeys(cover.decode(raw.strip(), ip=ip) for raw in raw_ids))


def _update(ip: str, user_id: UUID, conditions: list[ColumnElement[bool]], values: dict[str, Any]) -> int:
    try:
        with SessionLocal() as Session:
            with Session.begin():
                result = cast(CursorResult[Any], Session.execute(
                    update(Item).where(Item.user_id == user_id, *conditions).values(**values)
                    .execution_options(synchronize_session=False)))
                return result.rowcount
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)}, message="Inbox-elemek módosítása sikertelen.")


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def MarkInboxRead(ip: str, user_id: UUID, notification_ids: list[str], all_items: bool, read: bool) -> dict[str, int]:
    if not all_items and not notification_ids:
        raise ValidationError(ip=ip, extra={}, message="Adj meg legalább egy értesítés azonosítót, vagy használd az `all` mezőt.")
    conditions: list[ColumnElement[bool]] = [Item.deleted_at.is_(None)]
    conditions.append(Item.read_at.is_(None) if read else Item.read_at.is_not(None))
    if not all_items:
        conditions.append(Item.id.in_(DecodeNotificationIDs(ip, notification_ids)))
    return {"updated": _update(ip, user_id, conditions, {"read_at": _now() if read else None})}


def ArchiveInboxItems(ip: str, user_id: UUID, notification_ids: list[str], archived: bool) -> dict[str, int]:
    conditions: list[ColumnElement[bool]] = [
        Item.id.in_(DecodeNotificationIDs(ip, notification_ids)), Item.deleted_at.is_(None)]
    return {"updated": _update(ip, user_id, conditions, {"archived_at": _now() if archived else None})}


def DeleteInboxItems(ip: str, user_id: UUID, notification_ids: list[str]) -> dict[str, int]:
    """Soft delete: a `NOTIFICATION_INBOX_TRASH_DAYS` nap után a takarító véglegesen törli."""
    conditions: list[ColumnElement[bool]] = [
        Item.id.in_(DecodeNotificationIDs(ip, notification_ids)), Item.deleted_at.is_(None)]
    return {"updated": _update(ip, user_id, conditions, {"deleted_at": _now()})}
