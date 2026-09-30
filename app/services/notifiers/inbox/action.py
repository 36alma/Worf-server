"""Inbox-akció végrehajtása (pl. eseménymeghívás elfogadása).

Biztonsági sorrend: az elemet csak a saját, most is látható, nem törölt elemek közül töltjük be (különben 404 -
a létezés nem szivárog ki); az akciónak az elem típusához kell tartoznia; végrehajtás előtt az állapotot élőben
újraszámoljuk (jogosultság, relevancia), és a műveletet a domain saját kódútja hajtja végre (ugyanaz, mint a
REST route-é), így az inbox nem kerüli meg a domain ellenőrzéseit."""
import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from core import BusinessRuleError, DatabaseError, PermissionDeniedError, RecordNotFoundError, ValidationError, logger
from db.session import SessionLocal
from models import InboxActionStatus, NotificationInboxItem
from services.notifiers.inbox.actions import (
    ACTION_HANDLERS,
    ACTION_OPEN,
    STATUS_FORBIDDEN,
    STATUS_PENDING,
)
from services.notifiers.inbox.cover import NotificationIDCorver
from services.notifiers.inbox.read import EncodeEntityID
from services.notifiers.inbox.visibility import VisibleInboxClause
from services.group.utils.get.group_id import GroupID

Item = NotificationInboxItem


def _load_item(ip: str, user_id: UUID, item_id: UUID) -> NotificationInboxItem:
    try:
        with SessionLocal() as Session:
            item = Session.execute(select(Item).where(
                Item.id == item_id,
                Item.user_id == user_id,
                Item.deleted_at.is_(None),
                VisibleInboxClause(user_id),
            )).scalar_one_or_none()
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message=f"(USER_ID:{user_id}) Inbox-elem lekérdezése sikertelen: {exc}")
    if item is None:
        raise RecordNotFoundError(
            ip=ip, message=f"(USER_ID:{user_id} NOTIFICATION_ID:{item_id}) Az értesítés nem található.",
            client_message="Az értesítés nem található.")
    return item


def _mark(ip: str, item: NotificationInboxItem, **values: Any) -> None:
    try:
        with SessionLocal() as Session:
            with Session.begin():
                Session.execute(update(Item).where(Item.id == item.id, Item.user_id == item.user_id).values(**values))
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message=f"(NOTIFICATION_ID:{item.id}) Inbox-elem frissítése sikertelen: {exc}")


def _open(ip: str, item: NotificationInboxItem, notification_id: str) -> dict[str, Any]:
    if item.read_at is None:
        _mark(ip, item, read_at=datetime.datetime.now(datetime.timezone.utc))
    return {
        "notification_id": notification_id,
        "action": ACTION_OPEN,
        "target": {
            "entity_type": item.entity_type,
            "entity_id": EncodeEntityID(item.entity_type, item.entity_id),
            "group_id": GroupID().encode(item.group_id) if item.group_id is not None else None,
        },
    }


def ExecuteInboxAction(ip: str, user_id: UUID, notification_id: str, action: str) -> dict[str, Any]:
    item = _load_item(ip, user_id, NotificationIDCorver().decode(notification_id.strip(), ip=ip))
    if action == ACTION_OPEN:
        return _open(ip, item, notification_id)

    handler = ACTION_HANDLERS.get(item.action_kind or "")
    if handler is None or action not in handler.actions:
        raise ValidationError(
            ip=ip, message=f"(NOTIFICATION_ID:{item.id} ACTION:{action}) Az értesítéshez nem tartozik ilyen akció.",
            client_message="Az értesítéshez nem tartozik ilyen akció.")

    state = handler.evaluate(ip, item, user_id)
    if state.status == STATUS_FORBIDDEN:
        raise PermissionDeniedError(
            ip=ip, message=f"(USER_ID:{user_id} NOTIFICATION_ID:{item.id} ACTION:{action}) Nincs jogosultság az akcióhoz.")
    if state.status != STATUS_PENDING:
        cached = state.cached_status()
        if cached is not None and cached != item.action_status:
            _mark(ip, item, action_status=cached, action_result=state.result)
        raise BusinessRuleError(
            ip=ip, message=(f"(NOTIFICATION_ID:{item.id} ACTION:{action} STATUS:{state.status}) "
                            "Az akció már nem hajtható végre."),
            client_message="Ez az akció már nem hajtható végre.")

    result = handler.execute(ip, item, user_id, action)
    _mark(ip, item, action_status=InboxActionStatus.COMPLETED, action_result=result,
          read_at=item.read_at or datetime.datetime.now(datetime.timezone.utc))
    logger.info(ip, e=(f"(USER_ID:{user_id} NOTIFICATION_ID:{item.id} KIND:{item.action_kind} "
                       f"ACTION:{action} RESULT:{result}) Inbox-akció végrehajtva."))
    return {"notification_id": notification_id, "action": action, "status": "COMPLETED", "result": result}
