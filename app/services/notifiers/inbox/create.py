"""Inbox-elemek létrehozása egy kiküldött értesítésből (a `Notifiers` hívja, a már szűrt címzettekre)."""
import datetime
from typing import Iterable
from uuid import UUID

import uuid6
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from conf.notifiers.structures.base import BaseNotifier
from core import DatabaseError, logger
from db.session import SessionLocal
from models import InboxActionStatus, NotificationInboxItem
from services.notifiers.inbox.cipher import ENC_VERSION, InboxContentCipher
from services.notifiers.inbox.render import RenderInboxContent


def _fill(
    row: NotificationInboxItem, message_obj: BaseNotifier, cipher: InboxContentCipher,
    title: str, body: str, now: datetime.datetime,
) -> None:
    context = message_obj.context
    row.notification_type = message_obj.Type
    row.category = message_obj.category
    row.group_id = context.group_id
    row.entity_type = context.entity_type
    row.entity_id = context.entity_id
    row.actor_user_id = context.actor_user_id
    row.title_enc = cipher.encrypt(title, field="title", item_id=row.id, user_id=row.user_id)
    row.body_enc = cipher.encrypt(body, field="body", item_id=row.id, user_id=row.user_id)
    row.enc_version = ENC_VERSION
    row.action_kind = message_obj.action_kind
    row.action_status = InboxActionStatus.PENDING if message_obj.action_kind else InboxActionStatus.NONE
    row.action_result = None
    # Egy ismételt értesítés (pl. újrameghívás) újra olvasatlanként, a lista elején jelenik meg.
    row.read_at = None
    row.archived_at = None
    row.deleted_at = None
    row.created_at = now


def CreateInboxItems(ip: str | bool, message_obj: BaseNotifier, user_ids: Iterable[UUID]) -> int:
    """Címzettenként egy inbox-elem. Ha az értesítésnek van `dedupe_key`-e, a címzett meglévő eleme frissül
    (új sor helyett), így ugyanarra a dologra érkező újabb értesítés nem duplikálódik. Visszatér a létrehozott
    vagy frissített elemek számával."""
    recipients = list(dict.fromkeys(user_ids))
    if not recipients:
        return 0
    title, body = RenderInboxContent(message_obj)
    cipher = InboxContentCipher()
    dedupe_key = message_obj.context.dedupe_key
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                existing: dict[UUID, NotificationInboxItem] = {}
                if dedupe_key is not None:
                    rows = Session.query(NotificationInboxItem).filter(
                        NotificationInboxItem.user_id.in_(recipients),
                        NotificationInboxItem.dedupe_key == dedupe_key,
                    ).all()
                    existing = {row.user_id: row for row in rows}
                for user_id in recipients:
                    row = existing.get(user_id)
                    if row is None:
                        row = NotificationInboxItem(id=uuid6.uuid7(), user_id=user_id, dedupe_key=dedupe_key)
                        Session.add(row)
                    _fill(row, message_obj, cipher, title, body, now)
    except IntegrityError as exc:
        # Két párhuzamos értesítés ugyanarra a dedupe_key-re: a másik már létrehozta az elemet.
        logger.warning(ip, {"type": str(message_obj.Type), "error_type": type(exc).__name__, "exc_orig": str(exc.orig)}, "Inbox-elem ütközés (dedupe), kihagyva.")
        return 0
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"type": str(message_obj.Type), "error_type": type(exc).__name__, "error_message": str(exc)}, message="Inbox-elemek létrehozása sikertelen.")
    logger.info(ip, {"type": str(message_obj.Type), "count": len(recipients)}, "Inbox-elemek létrehozva.")
    return len(recipients)
