"""A sikertelen vagy félbemaradt thumbnail generálás később újra lefut."""
import datetime
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from core import logger as logger_singleton  # noqa: E402
from db.base import Base  # noqa: E402
from models.user.user_model import User  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.files.files import Files  # noqa: E402
from models.files.folders import Folders  # noqa: E402

upload_module = importlib.import_module("services.files.upload_service")
image_module = importlib.import_module("services.files.image_service")

DELAYS = image_module.THUMBNAIL_RETRY_DELAYS
MAX_ATTEMPTS = image_module.THUMBNAIL_MAX_ATTEMPTS


class _FakeImageService:
    def __init__(self) -> None:
        self.fail = False
        self.calls: list[uuid.UUID] = []

    def process_upload(self, storage, object_key, file_id):
        self.calls.append(file_id)
        if self.fail:
            raise RuntimeError("storage down")
        return {"thumbnail_path": f"derived/{file_id}_thumb.webp",
                "preview_path": f"derived/{file_id}_preview.webp"}


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    for level in ("error", "info"):
        monkeypatch.setattr(logger_singleton, level, lambda *a, **k: None)


@pytest.fixture()
def session_factory(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__, Files.__table__, Folders.__table__])
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(upload_module, "SessionLocal", factory)
    yield factory
    engine.dispose()


@pytest.fixture()
def owner_id(session_factory) -> uuid.UUID:
    uid = uuid.uuid4()
    with session_factory() as session:
        session.add(User(id=uid, username="owner", email="owner@example.com", password="x", is_active=True))
        session.commit()
    return uid


@pytest.fixture()
def service():
    instance = upload_module.FileUploadService.__new__(upload_module.FileUploadService)
    instance.storage = object()
    instance.image_service = _FakeImageService()
    return instance


def _add(session_factory, owner, status="failed", attempts=1, age=None, **fields) -> uuid.UUID:
    fid = uuid.uuid4()
    attempted_at = None if age is None else datetime.datetime.now() - age
    with session_factory() as session:
        session.add(Files(
            id=fid, original_name="i.png", mime_type="image/png", size_bytes=1, owner_id=owner,
            scope="private", thumbnail_status=status, thumbnail_attempts=attempts,
            thumbnail_attempted_at=attempted_at, **fields))
        session.commit()
    return fid


def _get(session_factory, fid) -> Files:
    with session_factory() as session:
        return session.get(Files, fid)


@pytest.mark.parametrize("status", ["failed", "pending"])
def test_due_file_is_retried_and_becomes_ready(session_factory, owner_id, service, status):
    fid = _add(session_factory, owner_id, status=status, age=DELAYS[0] * 2)

    assert service.retry_thumbnails() == 1

    row = _get(session_factory, fid)
    assert row.thumbnail_status == "ready"
    assert row.thumbnail_attempts == 2
    assert row.thumbnail_path == f"derived/{fid}_thumb.webp"


def test_legacy_failed_row_without_timestamp_is_retried(session_factory, owner_id, service):
    _add(session_factory, owner_id, attempts=0)

    assert service.retry_thumbnails() == 1


@pytest.mark.parametrize("fields", [
    {"age": DELAYS[0] / 2},
    {"attempts": 2, "age": DELAYS[1] / 2},
    {"attempts": MAX_ATTEMPTS, "age": DELAYS[-1] * 2},
    {"status": "ready", "age": DELAYS[-1] * 2},
    {"status": "none", "attempts": 0},
    {"age": DELAYS[0] * 2, "deleted_at": datetime.datetime.now()},
])
def test_not_due_files_are_skipped(session_factory, owner_id, service, fields):
    _add(session_factory, owner_id, **fields)

    assert service.retry_thumbnails() == 0
    assert service.image_service.calls == []


def test_failing_file_is_tried_once_per_run_and_counted(session_factory, owner_id, service):
    service.image_service.fail = True
    fid = _add(session_factory, owner_id, age=DELAYS[0] * 2)

    assert service.retry_thumbnails() == 1

    row = _get(session_factory, fid)
    assert row.thumbnail_status == "failed"
    assert row.thumbnail_attempts == 2


def test_interrupted_last_attempt_ends_as_failed(session_factory, owner_id, service):
    fid = _add(session_factory, owner_id, status="pending", attempts=MAX_ATTEMPTS, age=DELAYS[0] * 2)

    assert service.retry_thumbnails() == 0
    assert _get(session_factory, fid).thumbnail_status == "failed"


def test_batch_limit(session_factory, owner_id, service):
    for _ in range(3):
        _add(session_factory, owner_id, attempts=0)

    assert service.retry_thumbnails(limit=2) == 2
