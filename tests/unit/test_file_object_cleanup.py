"""A végleges törlés minden útvonala törli a fájl thumbnail/preview objektumait is."""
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

gc_module = importlib.import_module("services.files.garbage_collection_service")
folder_module = importlib.import_module("services.files.folder_service")
upload_module = importlib.import_module("services.files.upload_service")
scheduler_module = importlib.import_module("services.scheduler")

IP = "127.0.0.1"


class _FakeStorage:
    def __init__(self) -> None:
        self.objects: set[str] = set()
        self.fail_on: set[str] = set()

    def delete_object(self, key):
        if key in self.fail_on:
            raise RuntimeError("storage down")
        self.objects.discard(key)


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
    for module in (gc_module, folder_module, upload_module, scheduler_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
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
def storage() -> _FakeStorage:
    return _FakeStorage()


def _file(session_factory, storage, owner, status="ready", **fields) -> tuple[uuid.UUID, set[str]]:
    fid = uuid.uuid4()
    with session_factory() as session:
        session.add(Files(
            id=fid, original_name="i.png", mime_type="image/png", size_bytes=1,
            owner_id=owner, scope="private", thumbnail_status=status, **fields))
        session.commit()
    keys = {f"users/{owner}/{fid}"}
    if status != "none":
        keys |= {f"derived/{fid}_thumb.webp", f"derived/{fid}_preview.webp"}
    storage.objects |= keys
    return fid, keys


def _with_storage(service, storage):
    service.storage = storage
    return service


@pytest.mark.parametrize("status", ["ready", "failed", "pending", "none"])
def test_permanent_file_delete_removes_every_object(session_factory, storage, owner_id, status):
    fid, _ = _file(session_factory, storage, owner_id, status)
    _, kept = _file(session_factory, storage, owner_id)
    service = _with_storage(gc_module.FileGarbageCollectionService(), storage)

    service.permanent_delete_file(file_id=fid, user_id=owner_id, ip=IP)

    assert storage.objects == kept


def test_permanent_folder_delete_removes_derived_objects(session_factory, storage, owner_id):
    folder_id = uuid.uuid4()
    with session_factory() as session:
        session.add(Folders(id=folder_id, name="f", owner_id=owner_id, scope="private"))
        session.commit()
    _file(session_factory, storage, owner_id, folder_id=folder_id)
    service = _with_storage(folder_module.FolderService(), storage)
    # az audit bejegyzés itt nem tárgy (a tábla sincs létrehozva)
    service.audit.log_action = lambda **kwargs: None

    service.permanent_delete_folder(folder_id=folder_id, user_id=owner_id, ip=IP)

    assert storage.objects == set()


def test_expired_trash_cleanup_removes_derived_objects(session_factory, storage, owner_id):
    _file(session_factory, storage, owner_id, deleted_at=datetime.datetime(2000, 1, 1))
    _, kept = _file(session_factory, storage, owner_id)
    scheduler = _with_storage(scheduler_module.CleanupScheduler(), storage)

    scheduler._cleanup_expired_files()

    assert storage.objects == kept


def test_one_failing_delete_does_not_stop_the_rest(session_factory, storage, owner_id):
    fid, _ = _file(session_factory, storage, owner_id)
    original = f"users/{owner_id}/{fid}"
    storage.fail_on = {original}
    service = _with_storage(gc_module.FileGarbageCollectionService(), storage)

    service.permanent_delete_file(file_id=fid, user_id=owner_id, ip=IP)

    assert storage.objects == {original}
    with session_factory() as session:
        assert session.get(Files, fid) is None


def test_thumbnails_of_a_meanwhile_deleted_file_are_removed(
        session_factory, storage, monkeypatch):
    fid = uuid.uuid4()
    service = _with_storage(upload_module.FileUploadService(), storage)

    def _generate(store, object_key, file_id):
        store.objects |= {f"derived/{file_id}_thumb.webp", f"derived/{file_id}_preview.webp"}
        return {"thumbnail_path": "t", "preview_path": "p"}

    monkeypatch.setattr(service.image_service, "process_upload", _generate)

    service._generate_thumbnails_task(fid, "users/x/y")

    assert storage.objects == set()
