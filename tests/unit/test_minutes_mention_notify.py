"""`@mention` diff-on-save értesítés unit tesztjei napirendi pont create/modify esetén (7. fázis)."""
import datetime
import importlib
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)
from services.user.utils.get.user_id_corver import UserID  # noqa: E402

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_agenda_module = importlib.import_module("services.minutes.utils.create.agenda_item")
modify_agenda_module = importlib.import_module("services.minutes.utils.modify.agenda_item")

IP = "127.0.0.1"
_user_codec = UserID()

_ALL_MODULES = (minutes_module, create_minutes_module, create_agenda_module, modify_agenda_module)


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            meeting_minutes_model.MeetingMinutes.__table__,
            MeetingMinutesTag.__table__,
            meeting_minutes_history_model.MeetingMinutesHistory.__table__,
            meeting_agenda_item_model.MeetingAgendaItem.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _no_real_notifications():
    with (
        patch.object(minutes_module, "Notifiers") as mock_notifiers_cls,
        patch.object(minutes_module, "GetGroupName", return_value="Teszt csoport"),
    ):
        mock_notifiers_cls.return_value = AsyncMock()
        yield mock_notifiers_cls


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in _ALL_MODULES:
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create_minutes(service, group_id):
    return service.create(
        ip=IP, group_id=group_id, subject="Mention teszt",
        meeting_date=_now(), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def _mention_span(user_id) -> str:
    token = _user_codec.encode(user_id)
    return f'<span data-mention-type="user" data-mention-id="{token}">@Teszt</span>'


def test_add_agenda_item_with_new_mention_sends_one_notification(service, _no_real_notifications):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    actor = uuid.uuid4()
    mentioned = uuid.uuid4()

    service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=actor,
        content_html=f"<p>Szia {_mention_span(mentioned)}</p>",
    )

    assert _no_real_notifications.call_count == 1
    _, kwargs = _no_real_notifications.call_args
    assert kwargs["message_obj"].receiver_user_id == [mentioned]


def test_add_agenda_item_does_not_notify_self_mention(service, _no_real_notifications):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    actor = uuid.uuid4()

    service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=actor,
        content_html=f"<p>{_mention_span(actor)}</p>",
    )

    assert _no_real_notifications.call_count == 0


def test_modify_agenda_item_only_notifies_newly_added_mention(service, _no_real_notifications):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    actor = uuid.uuid4()
    first_mention = uuid.uuid4()
    second_mention = uuid.uuid4()

    agenda_item_id = service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=actor,
        content_html=f"<p>{_mention_span(first_mention)}</p>",
    )
    assert _no_real_notifications.call_count == 1

    service.modify_agenda_item(
        ip=IP, agenda_item_id=agenda_item_id, group_id=group_id, actor_user_id=actor,
        content_html=f"<p>{_mention_span(first_mention)}{_mention_span(second_mention)}</p>",
    )
    assert _no_real_notifications.call_count == 2
    _, kwargs = _no_real_notifications.call_args
    assert kwargs["message_obj"].receiver_user_id == [second_mention]


def test_modify_agenda_item_unchanged_mention_does_not_renotify(service, _no_real_notifications):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    actor = uuid.uuid4()
    mentioned = uuid.uuid4()

    agenda_item_id = service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=actor,
        content_html=f"<p>{_mention_span(mentioned)}</p>",
    )
    assert _no_real_notifications.call_count == 1

    service.modify_agenda_item(
        ip=IP, agenda_item_id=agenda_item_id, group_id=group_id, actor_user_id=actor,
        title="Átnevezett napirendi pont",
    )
    assert _no_real_notifications.call_count == 1


def test_agenda_item_content_html_is_sanitized_on_save(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)

    agenda_item_id = service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=uuid.uuid4(),
        content_html="<p>Szöveg</p><script>alert(1)</script>",
    )

    with session_factory() as session:
        row = session.get(meeting_agenda_item_model.MeetingAgendaItem, agenda_item_id)
        assert "<script" not in row.content_html
