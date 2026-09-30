"""Jegyzőkönyv napirendi pont: másik jegyzőkönyvre hivatkozás igen, önmagára nem."""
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
from services.minutes.utils.get.cover import MeetingMinutesIDCorver  # noqa: E402

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_agenda_module = importlib.import_module("services.minutes.utils.create.agenda_item")
modify_agenda_module = importlib.import_module("services.minutes.utils.modify.agenda_item")

IP = "127.0.0.1"
_minutes_codec = MeetingMinutesIDCorver()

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


def _create_minutes(service, group_id):
    return service.create(
        ip=IP, group_id=group_id, subject="Önhivatkozás teszt",
        meeting_date=datetime.datetime.now(datetime.timezone.utc), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def _minutes_chip(minutes_id) -> str:
    token = _minutes_codec.encode(minutes_id)
    return f'<span data-command-type="minutes" data-command-id="{token}">Jegyzőkönyv</span>'


def test_add_agenda_item_referencing_another_minutes_is_allowed(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    other_minutes_id = _create_minutes(service, group_id)

    service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Pont", actor_user_id=uuid.uuid4(),
        content_html=f"<p>{_minutes_chip(other_minutes_id)}</p>",
    )


def test_add_agenda_item_referencing_its_own_minutes_is_rejected(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.add_agenda_item(
            ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
            title="Pont", actor_user_id=uuid.uuid4(),
            content_html=f"<p>{_minutes_chip(minutes_id)}</p>",
        )
    assert getattr(exc_info.value, "status_code", None) == 422


def test_modify_agenda_item_referencing_its_own_minutes_is_rejected(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    agenda_item_id = service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Pont", actor_user_id=uuid.uuid4(), content_html="<p>rendben</p>",
    )

    with pytest.raises(Exception) as exc_info:
        service.modify_agenda_item(
            ip=IP, agenda_item_id=agenda_item_id, group_id=group_id, actor_user_id=uuid.uuid4(),
            content_html=f"<p>{_minutes_chip(minutes_id)}</p>",
        )
    assert getattr(exc_info.value, "status_code", None) == 422


def test_modify_agenda_item_without_content_is_unaffected(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    agenda_item_id = service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Pont", actor_user_id=uuid.uuid4(), content_html="<p>rendben</p>",
    )

    service.modify_agenda_item(
        ip=IP, agenda_item_id=agenda_item_id, group_id=group_id,
        actor_user_id=uuid.uuid4(), title="Átnevezve",
    )
