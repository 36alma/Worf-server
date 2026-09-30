"""Közös sqlite-világ az értesítési beállítások, a kiküldési pipeline és az inbox unit tesztjeihez."""
import datetime
import importlib
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import (  # noqa: E402
    NotificationInboxItem,
    NotificationOptOut,
    event_invitation_model,
    event_rsvp_model,
    group_calendar_event_model,
    group_calendar_model,
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    groups_model,
    push_tokens_model,
    user_model,
)

APP_DIR = Path(__file__).resolve().parents[2] / "app"
IP = "127.0.0.1"
UTC = datetime.timezone.utc
EVENT_READ = "group.calendar.event.read"
EVENT_RSVP = "group.calendar.event.rsvp"
TASK_READ = "group.task.read"

TABLES = [
    user_model.User.__table__,
    groups_model.Groups.__table__,
    group_members_models.GroupMembers.__table__,
    group_permissions_model.GroupPermissions.__table__,
    group_role_permission_model.GroupRolePermission.__table__,
    push_tokens_model.PushTokens.__table__,
    group_calendar_model.GroupCalendar.__table__,
    group_calendar_event_model.GroupCalendarEvent.__table__,
    event_invitation_model.EventInvitation.__table__,
    event_rsvp_model.EventRsvp.__table__,
    NotificationOptOut.__table__,
    NotificationInboxItem.__table__,
]

# Minden modul, amely `from db.session import SessionLocal`-lal dolgozik az érintett kódutakon.
SESSION_MODULES = [
    "services.notifiers.Main.recipients",
    "services.notifiers.Main.notifiers",
    "services.notifiers.inbox.create",
    "services.notifiers.inbox.read",
    "services.notifiers.inbox.mark",
    "services.notifiers.inbox.action",
    "services.notifiers.inbox.purge",
    "services.notifiers.inbox.actions.event_invitation",
    "services.notifiers.preferences.preferences",
    "services.permissions.group_scope",
    "services.group.group",
    "services.group.utils.create.event_invitation",
    "services.group.utils.create.event_rsvp",
    "services.group.utils.modify.event_invitation",
]


class FakeChannels:
    """A külső csatornák (SMTP, Expo, Telegram) helyett rögzíti, kinek ment volna üzenet."""

    def __init__(self) -> None:
        self.mail: list[list[uuid.UUID]] = []
        self.push: list[list[uuid.UUID]] = []
        self.telegram: list[int] = []

    def install(self, monkeypatch) -> None:
        notifiers_module = importlib.import_module("services.notifiers.Main.notifiers")
        channels = self

        class _Mail:
            def __init__(self, message_obj, recipients=None):
                channels.mail.append(list(recipients or []))

            async def __call__(self):
                return []

        class _Push:
            def __init__(self, user_id, root, filename, message_obj):
                channels.push.append(list(user_id))

            async def __call__(self):
                return {}

        class _TelegramDM:
            def __init__(self, recipient, data):
                channels.telegram.append(recipient)

            async def __call__(self):
                return None

        class _TelegramModule:
            TelegramSendMessageDM = _TelegramDM

        monkeypatch.setattr(notifiers_module, "MailSend", _Mail)
        monkeypatch.setattr(notifiers_module, "PushSend", _Push)
        monkeypatch.setattr(notifiers_module, "send_message_dm", _TelegramModule)


class World:
    def __init__(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine, tables=TABLES)
        self.factory = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self._permission_ids: dict[str, uuid.UUID] = {}

    def patch(self, monkeypatch) -> None:
        for name in SESSION_MODULES:
            monkeypatch.setattr(importlib.import_module(name), "SessionLocal", self.factory)
        # A sablonok (push/mail/telegram) útvonala az `app/` könyvtárhoz relatív.
        monkeypatch.chdir(APP_DIR)

    def dispose(self) -> None:
        self.engine.dispose()

    def add(self, *rows: Any) -> None:
        with self.factory() as session:
            session.add_all(rows)
            session.commit()

    def user(self, name: str, active: bool = True, telegram_id: int | None = None, push: bool = False) -> uuid.UUID:
        user_id = uuid.uuid4()
        rows: list[Any] = [user_model.User(
            id=user_id, username=name, email=f"{name}@example.com", password="x",
            full_name=f"{name} teljes név", is_active=active, telegram_id=telegram_id)]
        if push:
            rows.append(push_tokens_model.PushTokens(
                id=uuid.uuid4(), user_id=user_id, token=f"ExponentPushToken[{name}]", is_active=True))
        self.add(*rows)
        return user_id

    def group(self, name: str = "Csoport") -> uuid.UUID:
        group_id = uuid.uuid4()
        self.add(groups_model.Groups(id=group_id, name=name, description="teszt"))
        return group_id

    def _permission_id(self, session, name: str) -> uuid.UUID:
        if name not in self._permission_ids:
            row = group_permissions_model.GroupPermissions(name=name)
            session.add(row)
            session.flush()
            self._permission_ids[name] = row.id
        return self._permission_ids[name]

    def join(self, group_id: uuid.UUID, user_id: uuid.UUID, permissions: list[str] | None = None) -> None:
        """Tagság; `permissions` esetén egy olyan szerepkörrel, amely pontosan ezeket a jogokat adja."""
        role_id = uuid.uuid4() if permissions else None
        with self.factory() as session:
            for name in permissions or []:
                session.add(group_role_permission_model.GroupRolePermission(
                    group_role_id=role_id, group_permission_id=self._permission_id(session, name)))
            session.add(group_members_models.GroupMembers(group_id=group_id, user_id=user_id, group_role_id=role_id))
            session.commit()

    def leave(self, group_id: uuid.UUID, user_id: uuid.UUID) -> None:
        with self.factory() as session:
            session.query(group_members_models.GroupMembers).filter_by(group_id=group_id, user_id=user_id).delete()
            session.commit()

    def calendar(self, group_id: uuid.UUID) -> uuid.UUID:
        calendar_id = uuid.uuid4()
        self.add(group_calendar_model.GroupCalendar(id=calendar_id, group_id=group_id, calendar_name="Naptár"))
        return calendar_id

    def event(self, calendar_id: uuid.UUID, start: datetime.datetime | None = None, **overrides: Any) -> uuid.UUID:
        """Alapból holnapi esemény; a `start` időzóna nélküli falióra-idő UTC-ben (timezone="UTC")."""
        event_id = uuid.uuid4()
        start = start or (datetime.datetime.now(UTC) + datetime.timedelta(days=1)).replace(tzinfo=None)
        fields: dict[str, Any] = {
            "id": event_id, "calendar_id": calendar_id, "kind": "SINGLE", "name": "Csapatépítő",
            "start_at": start, "end_at": start + datetime.timedelta(hours=1), "timezone": "UTC",
        }
        fields.update(overrides)
        self.add(group_calendar_event_model.GroupCalendarEvent(**fields))
        return event_id

    def update_event(self, event_id: uuid.UUID, **values: Any) -> None:
        with self.factory() as session:
            session.query(group_calendar_event_model.GroupCalendarEvent).filter_by(id=event_id).update(values)
            session.commit()

    def opt_out(self, user_id: uuid.UUID, notification_type: str, channel, group_id: uuid.UUID | None = None) -> None:
        self.add(NotificationOptOut(
            user_id=user_id, notification_type=notification_type, channel=channel, group_id=group_id))

    def inbox_rows(self, user_id: uuid.UUID | None = None) -> list[NotificationInboxItem]:
        with self.factory() as session:
            query = session.query(NotificationInboxItem)
            if user_id is not None:
                query = query.filter(NotificationInboxItem.user_id == user_id)
            rows = query.all()
            session.expunge_all()
            return rows

    def invitation_status(self, event_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
        with self.factory() as session:
            return session.query(event_invitation_model.EventInvitation.status).filter_by(
                event_id=event_id, invited_user_id=user_id).scalar()

    def rsvp_status(self, event_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
        with self.factory() as session:
            return session.query(event_rsvp_model.EventRsvp.status).filter_by(
                event_id=event_id, user_id=user_id).scalar()
