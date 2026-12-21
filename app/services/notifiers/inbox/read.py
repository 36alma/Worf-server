"""Az inbox listázása és az olvasatlan elemek száma.

Minden lekérdezés a hívó saját elemeire szűr (`user_id`), és csak a most is látható elemeket adja ki
(`VisibleInboxClause`). A cím és a szöveg visszafejtve, egyszerű szövegként (plain text) megy ki; a frontendnek
szövegként kell megjelenítenie, sosem HTML-ként."""
import base64
import binascii
import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, ValidationError, logger
from db.session import SessionLocal
from models import InboxActionStatus, NotificationInboxItem, user_model
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.notifiers.inbox.actions import (
    ACTION_HANDLERS,
    ActionState,
    CachedActionState,
)
from services.notifiers.inbox.cipher import InboxContentCipher, InboxDecryptError
from services.notifiers.inbox.cover import NotificationIDCorver
from services.notifiers.inbox.visibility import VisibleInboxClause
from services.permissions.group_scope import GroupNamesByID
from services.post.utils.get.post_id_cover import PostIDCover
from services.task.utils.get.cover import TaskIDCorver
from services.user.utils.get.user_id_corver import UserID
from utils.isoutc import IsoUtc

Item = NotificationInboxItem
MAX_LOAD_NUMBER = 50


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)


def _encode_cursor(item: NotificationInboxItem) -> str:
    raw = f"{IsoUtc(item.created_at)}|{NotificationIDCorver().encode(item.id)}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(ip: str, value: str) -> tuple[datetime.datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        timestamp, encoded_id = raw.split("|", 1)
        created_at = _as_utc(datetime.datetime.fromisoformat(timestamp))
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise ValidationError(ip=ip, extra={}, message="A `before` érték nem érvényes kurzor.")
    return created_at, NotificationIDCorver().decode(encoded_id, ip=ip)


def _filter_conditions(filter_name: str, category: str | None) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Item.deleted_at.is_(None)]
    if filter_name == "archived":
        conditions.append(Item.archived_at.is_not(None))
    else:
        conditions.append(Item.archived_at.is_(None))
    if filter_name == "unread":
        conditions.append(Item.read_at.is_(None))
    elif filter_name == "actionable":
        conditions.append(Item.action_status == InboxActionStatus.PENDING)
    if category is not None:
        conditions.append(Item.category == category)
    return conditions


def EncodeEntityID(entity_type: str | None, entity_id: UUID | None) -> str | None:
    """Az elem tárgyának azonosítója az adott domain saját kódolásával (a frontend ezt küldi vissza)."""
    if entity_id is None:
        return None
    if entity_type == "task":
        return TaskIDCorver().encode(entity_id)
    if entity_type == "minutes":
        return MeetingMinutesIDCorver().encode(entity_id)
    if entity_type == "post":
        return PostIDCover().encode(entity_id)
    # Az esemény azonosítója a meglévő naptár-API-ban is nyers UUID.
    return str(entity_id)


def ActionStateFor(ip: str, item: NotificationInboxItem, user_id: UUID) -> ActionState | None:
    """Az elem akciójának állapota: PENDING gyorsítótár esetén élő kiértékeléssel, különben a tárolt végleges
    állapotból. None, ha az elemhez nem tartozik akció."""
    if item.action_kind is None:
        return None
    handler = ACTION_HANDLERS.get(item.action_kind)
    if handler is None:
        return None
    if item.action_status != InboxActionStatus.PENDING:
        return CachedActionState(item)
    return handler.evaluate(ip, item, user_id)


def _refresh_cached_status(ip: str, states: dict[UUID, ActionState], items: list[NotificationInboxItem]) -> None:
    """A tárolt akció-állapot lusta frissítése az élő kiértékelés alapján (a `actionable` szűrőhöz)."""
    changed = [
        (item, cached, state.result) for item in items
        if (state := states.get(item.id)) is not None
        and (cached := state.cached_status()) is not None and cached != item.action_status
    ]
    if not changed:
        return
    try:
        with SessionLocal() as Session:
            with Session.begin():
                for item, cached, result in changed:
                    Session.execute(update(Item).where(Item.id == item.id, Item.user_id == item.user_id).values(
                        action_status=cached, action_result=result))
    except SQLAlchemyError as exc:
        # Csak gyorsítótár: a hiba nem akadályozza a listázást.
        logger.error(ip, {"error_type": type(exc).__name__, "error_message": str(exc)}, "Inbox akció-állapot frissítése sikertelen.")


def _actor_names(Session: OrmSession, actor_ids: set[UUID]) -> dict[UUID, str | None]:
    if not actor_ids:
        return {}
    rows = Session.query(user_model.User.id, user_model.User.full_name).filter(
        user_model.User.id.in_(actor_ids)).all()
    return {row[0]: row[1] for row in rows}


def SerializeInboxItem(
    ip: str, item: NotificationInboxItem, cipher: InboxContentCipher, group_names: dict[UUID, str],
    actor_names: dict[UUID, str | None], action: ActionState | None,
) -> dict[str, Any] | None:
    try:
        title = cipher.decrypt(item.title_enc, field="title", item_id=item.id, user_id=item.user_id,
                               enc_version=item.enc_version)
        body = cipher.decrypt(item.body_enc, field="body", item_id=item.id, user_id=item.user_id,
                              enc_version=item.enc_version)
    except InboxDecryptError as exc:
        # Sérült vagy manipulált (pl. más sorból átmásolt) tartalom: az elem nem jelenik meg.
        logger.error(ip, {"error_type": type(exc).__name__, "item_id": str(item.id), "user_id": str(item.user_id), "error_message": str(exc)}, "Inbox-tartalom nem fejthető vissza.")
        return None
    return {
        "notification_id": NotificationIDCorver().encode(item.id),
        "notification_type": item.notification_type,
        "category": item.category,
        "title": title,
        "body": body,
        "group_id": GroupID().encode(item.group_id) if item.group_id is not None else None,
        "group_name": group_names.get(item.group_id) if item.group_id is not None else None,
        "entity": {
            "type": item.entity_type,
            "id": EncodeEntityID(item.entity_type, item.entity_id),
        } if item.entity_type is not None and item.entity_id is not None else None,
        "actor": {
            "user_id": UserID().encode(item.actor_user_id),
            "full_name": actor_names.get(item.actor_user_id),
        } if item.actor_user_id is not None else None,
        "created_at": IsoUtc(item.created_at),
        "read": item.read_at is not None,
        "archived": item.archived_at is not None,
        "action": action.as_dict(item.action_kind) if action is not None and item.action_kind else None,
    }


def ListInboxItems(
    ip: str, user_id: UUID, filter_name: str = "all", category: str | None = None,
    before: str | None = None, load_number: int = 20,
) -> dict[str, Any]:
    """Legújabb elöl; kurzor-lapozás: a `next_before` értéket kell `before`-ként visszaküldeni."""
    load_number = max(1, min(load_number, MAX_LOAD_NUMBER))
    cursor = _decode_cursor(ip, before) if before else None
    conditions = [Item.user_id == user_id, VisibleInboxClause(user_id), *_filter_conditions(filter_name, category)]
    if cursor is not None:
        created_at, row_id = cursor
        conditions.append(or_(Item.created_at < created_at, and_(Item.created_at == created_at, Item.id < row_id)))
    try:
        with SessionLocal() as Session:
            rows = Session.execute(
                select(Item).where(*conditions).order_by(Item.created_at.desc(), Item.id.desc()).limit(load_number + 1)
            ).scalars().all()
            page = list(rows[:load_number])
            actor_names = _actor_names(Session, {item.actor_user_id for item in page if item.actor_user_id is not None})
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)}, message="Inbox lekérdezése sikertelen.")
    states = {item.id: state for item in page if (state := ActionStateFor(ip, item, user_id)) is not None}
    _refresh_cached_status(ip, states, page)
    group_names = GroupNamesByID(ip, {item.group_id for item in page if item.group_id is not None})
    cipher = InboxContentCipher()
    items = [
        serialized for item in page
        if (serialized := SerializeInboxItem(ip, item, cipher, group_names, actor_names, states.get(item.id))) is not None
    ]
    return {
        "items": items,
        "next_before": _encode_cursor(page[-1]) if len(rows) > load_number else None,
    }


def CountUnreadInboxItems(ip: str, user_id: UUID) -> dict[str, int]:
    try:
        with SessionLocal() as Session:
            unread = Session.execute(select(func.count(Item.id)).where(
                Item.user_id == user_id,
                VisibleInboxClause(user_id),
                Item.deleted_at.is_(None),
                Item.archived_at.is_(None),
                Item.read_at.is_(None),
            )).scalar_one()
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)}, message="Olvasatlan értesítések számolása sikertelen.")
    return {"unread": int(unread)}
