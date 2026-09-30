"""Jegyzőkönyv-melléklet (Files modul újrafelhasználás) unit tesztjei."""
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
)
from models.files.files import Files  # noqa: E402

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_attachment_module = importlib.import_module("services.minutes.utils.create.attachment")
delete_attachment_module = importlib.import_module("services.minutes.utils.delete.attachment")

IP = "127.0.0.1"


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
            meeting_attachment_model.MeetingAttachment.__table__,
            Files.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in (minutes_module, create_minutes_module, create_attachment_module, delete_attachment_module):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _make_minutes(service, group_id):
    import datetime
    return service.create(
        ip=IP, group_id=group_id, subject="Melléklet teszt",
        meeting_date=datetime.datetime.now(datetime.timezone.utc), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def _make_file(session_factory, group_id, owner_id=None):
    file_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(Files(
                id=file_id,
                original_name="jelenleti_iv.pdf",
                mime_type="application/pdf",
                owner_id=owner_id or uuid.uuid4(),
                scope="group",
                group_id=group_id,
            ))
    return file_id


def test_link_attachment_creates_join_row(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    file_id = _make_file(session_factory, group_id)

    attachment_id = service.link_attachment(
        ip=IP, minutes_id=minutes_id, group_id=group_id, file_id=file_id,
        actor_user_id=uuid.uuid4(), label="Jelenléti ív",
    )
    assert isinstance(attachment_id, uuid.UUID)

    with session_factory() as session:
        db_attachment = session.get(meeting_attachment_model.MeetingAttachment, attachment_id)
        assert db_attachment is not None
        assert db_attachment.file_id == file_id
        assert db_attachment.label == "Jelenléti ív"


def test_link_attachment_rejects_file_from_other_group(service, session_factory):
    group_id = uuid.uuid4()
    other_group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    file_id = _make_file(session_factory, other_group_id)

    with pytest.raises(Exception) as exc_info:
        service.link_attachment(
            ip=IP, minutes_id=minutes_id, group_id=group_id, file_id=file_id,
            actor_user_id=uuid.uuid4(),
        )
    assert getattr(exc_info.value, "status_code", None) == 404


def test_unlink_attachment_removes_join_row_but_not_file(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _make_minutes(service, group_id)
    file_id = _make_file(session_factory, group_id)
    attachment_id = service.link_attachment(
        ip=IP, minutes_id=minutes_id, group_id=group_id, file_id=file_id, actor_user_id=uuid.uuid4())

    removed = service.unlink_attachment(
        ip=IP, attachment_id=attachment_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert removed is True

    with session_factory() as session:
        assert session.get(meeting_attachment_model.MeetingAttachment, attachment_id) is None
        assert session.get(Files, file_id) is not None
