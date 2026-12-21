"""Automatikus csoportos Post létrehozása jegyzőkönyv jóváhagyásakor (4. fázis)."""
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
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_participant_module = importlib.import_module("services.minutes.utils.create.participant")

IP = "127.0.0.1"

_MODULES = (minutes_module, create_minutes_module, create_participant_module)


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
            GroupMembers.__table__,
            GroupRoles.__table__,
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
    for module in _MODULES:
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create_minutes(service, group_id):
    return service.create(
        ip=IP, group_id=group_id, subject="Auto-post teszt",
        meeting_date=_now(), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def test_auto_post_skipped_when_category_not_configured(service, monkeypatch):
    monkeypatch.setattr(minutes_module.config, "MEETING_MINUTES_POST_CATEGORY_ID", None)
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness = uuid.uuid4()
    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="WITNESS",
        actor_user_id=uuid.uuid4(), user_id=witness,
    )
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    with patch.object(minutes_module, "PostServices") as mock_post_services:
        service.cast_witness_vote(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness, decision="APPROVE")
        mock_post_services.create_post.assert_not_called()


def test_auto_post_fires_once_when_last_witness_approves(service, monkeypatch):
    monkeypatch.setattr(minutes_module.config, "MEETING_MINUTES_POST_CATEGORY_ID", uuid.uuid4())
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness_a = uuid.uuid4()
    witness_b = uuid.uuid4()
    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="WITNESS",
        actor_user_id=uuid.uuid4(), user_id=witness_a,
    )
    service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="WITNESS",
        actor_user_id=uuid.uuid4(), user_id=witness_b,
    )
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    with patch.object(minutes_module, "PostServices") as mock_post_services:
        service.cast_witness_vote(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_a, decision="APPROVE")
        mock_post_services.create_post.assert_not_called()

        service.cast_witness_vote(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_b, decision="APPROVE")
        mock_post_services.create_post.assert_called_once()
