"""Az értesítés címzettjeinek feloldása csatornánként.

Sorrend (mindegyik lépés csak szűkít):
1. normalizálás és deduplikálás,
2. csak létező, aktív felhasználók,
3. a kiváltó felhasználó (`context.actor_user_id`) kihagyása - a saját műveletéről nem kap értesítést,
4. jogosultság: ha a típusnak van `required_group_permission`-je, csak az kapja meg, aki a `context.group_id`
   csoport aktív tagja, és rendelkezik a joggal. Csoportkontextus nélkül senki (fail-closed). A `members_only`
   típusok csoportkontextussal csak tagnak mennek,
5. a felhasználói kivételek (opt-out) csatornánként; a nem beállítható (biztonsági) típusoknál nincs hatásuk.
"""
from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from conf.notifiers.structures.base import BaseNotifier
from core import DatabaseError, logger
from db.session import SessionLocal
from models import NotificationChannel, NotificationOptOut, group_members_models, user_model

CHANNEL_BY_NAME: dict[str, NotificationChannel] = {
    "mail": NotificationChannel.MAIL,
    "push": NotificationChannel.PUSH,
    "telegram": NotificationChannel.TELEGRAM,
    "inbox": NotificationChannel.INBOX,
}


@dataclass
class ChannelRecipients:
    mail: list[UUID] = field(default_factory=lambda: list[UUID]())
    push: list[UUID] = field(default_factory=lambda: list[UUID]())
    telegram: list[UUID] = field(default_factory=lambda: list[UUID]())
    inbox: list[UUID] = field(default_factory=lambda: list[UUID]())


def NormalizeRecipients(receiver: UUID | list[UUID]) -> list[UUID]:
    receivers = receiver if isinstance(receiver, list) else [receiver]
    return list(dict.fromkeys(receivers))


class ResolveRecipients:
    def __init__(self, ip: str | bool, message_obj: BaseNotifier, channels: Iterable[str]) -> None:
        self.ip = ip
        self.message_obj = message_obj
        self.channels = [name for name in dict.fromkeys(channels) if name in CHANNEL_BY_NAME]

    def __call__(self) -> ChannelRecipients:
        user_ids = NormalizeRecipients(self.message_obj.receiver_user_id)
        user_ids = self._active(user_ids)
        user_ids = self._without_actor(user_ids)
        user_ids = self._authorized(user_ids)
        if not user_ids:
            return ChannelRecipients()
        muted = self._muted(user_ids)
        per_channel = {
            name: [user_id for user_id in user_ids if user_id not in muted.get(CHANNEL_BY_NAME[name], set())]
            for name in self.channels
        }
        return ChannelRecipients(**per_channel)

    def _active(self, user_ids: list[UUID]) -> list[UUID]:
        if not user_ids:
            return []
        try:
            with SessionLocal() as Session:
                active = set(Session.execute(
                    select(user_model.User.id).where(
                        user_model.User.id.in_(user_ids), user_model.User.is_active.is_(True))
                ).scalars().all())
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=self.ip, extra={"notifier_type": str(self.message_obj.Type), "error_type": type(exc).__name__, "error_message": str(exc)},
                                message="Címzettek lekérdezése sikertelen.")
        skipped = [user_id for user_id in user_ids if user_id not in active]
        if skipped:
            logger.warning(self.ip, {"notifier_type": str(self.message_obj.Type), "skipped_count": len(skipped)},
                           "Inaktív vagy nem létező címzett kihagyva.")
        return [user_id for user_id in user_ids if user_id in active]

    def _without_actor(self, user_ids: list[UUID]) -> list[UUID]:
        actor = self.message_obj.context.actor_user_id
        return [user_id for user_id in user_ids if user_id != actor]

    def _authorized(self, user_ids: list[UUID]) -> list[UUID]:
        permission = self.message_obj.required_group_permission
        if not user_ids:
            return user_ids
        if permission is None:
            return self._members(user_ids)
        group_id = self.message_obj.context.group_id
        if group_id is None:
            # Fail-closed: csoportkontextus nélkül nem ellenőrizhető a címzettek jogosultsága.
            logger.error(self.ip, {"notifier_type": str(self.message_obj.Type), "permission": str(permission)},
                         "A típus csoportjogosultságot ír elő, de az értesítésnek nincs csoportkontextusa; senki nem kapja meg.")
            return []
        # Lokális import: a `services.permissions` csomag betöltése a `services.group`-on át visszahúzná a
        # `services.notifiers`-t (körkörös import).
        from services.permissions.group_scope import UserIdsWithGroupPermissions
        allowed = UserIdsWithGroupPermissions(self.ip, group_id, user_ids, [permission])
        denied = [user_id for user_id in user_ids if user_id not in allowed]
        if denied:
            logger.info(self.ip, {"notifier_type": str(self.message_obj.Type), "denied_count": len(denied), "group_id": str(group_id)},
                        "Jogosultság hiányában kihagyott címzettek.")
        return [user_id for user_id in user_ids if user_id in allowed]

    def _members(self, user_ids: list[UUID]) -> list[UUID]:
        group_id = self.message_obj.context.group_id
        if not self.message_obj.members_only or group_id is None:
            return user_ids
        Members = group_members_models.GroupMembers
        try:
            with SessionLocal() as Session:
                members = set(Session.execute(
                    select(Members.user_id).where(Members.group_id == group_id, Members.user_id.in_(user_ids))
                ).scalars().all())
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=self.ip, extra={"notifier_type": str(self.message_obj.Type), "error_type": type(exc).__name__, "error_message": str(exc)},
                                message="Címzettek lekérdezése sikertelen.")
        return [user_id for user_id in user_ids if user_id in members]

    def _muted(self, user_ids: list[UUID]) -> dict[NotificationChannel, set[UUID]]:
        if not self.message_obj.user_configurable:
            return {}
        group_id = self.message_obj.context.group_id
        group_clause = (
            or_(NotificationOptOut.group_id.is_(None), NotificationOptOut.group_id == group_id)
            if group_id is not None else NotificationOptOut.group_id.is_(None)
        )
        try:
            with SessionLocal() as Session:
                rows = Session.execute(
                    select(NotificationOptOut.user_id, NotificationOptOut.channel).where(
                        NotificationOptOut.notification_type == self.message_obj.Type,
                        NotificationOptOut.user_id.in_(user_ids),
                        group_clause,
                    )
                ).all()
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=self.ip, extra={"notifier_type": str(self.message_obj.Type), "error_type": type(exc).__name__, "error_message": str(exc)},
                                message="Kivételek lekérdezése sikertelen.")
        muted: dict[NotificationChannel, set[UUID]] = {}
        for user_id, channel in rows:
            muted.setdefault(channel, set()).add(user_id)
        return muted
