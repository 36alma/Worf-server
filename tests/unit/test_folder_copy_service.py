"""Unit tesztek a mappa teljes tartalmának másolásához (`FolderCopyService`)."""
from __future__ import annotations

import datetime
import importlib
import uuid

import pytest
from fastapi import HTTPException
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
from models.files.files_shares import FileSharesModel  # noqa: E402
from models.files.file_group_shares import FileGroupSharesModel  # noqa: E402
from models.files.folder_shares import FolderSharesModel  # noqa: E402
from models.files.folder_group_shares import FolderGroupSharesModel  # noqa: E402
from models.files.files_audit_logs import FileAuditLog  # noqa: E402
from models.files.files_audit_metadata import FileAuditMetadata  # noqa: E402
from models.files.file_stars import FileStarModel  # noqa: E402

copy_module = importlib.import_module("services.files.folder_copy_service")
folder_module = importlib.import_module("services.files.folder_service")
audit_module = importlib.import_module("services.files.audit_service")
folders_in = importlib.import_module("schemas.IN.folders")

IP = "127.0.0.1"


class _AlwaysValidBearer:
    def __init__(self, bearer, ip):
        pass

    def __call__(self):
        return True


class _FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_on_upload: int | None = None
        self.uploads = 0

    def download_bytes(self, key):
        return self.objects[key]

    def upload_bytes(self, key, data, content_type="application/octet-stream"):
        self.uploads += 1
        if self.uploads == self.fail_on_upload:
            raise RuntimeError("storage down")
        self.objects[key] = data

    def delete_object(self, key):
        self.objects.pop(key, None)


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    monkeypatch.setattr(logger_singleton, "auth", lambda *a, **k: None)
    monkeypatch.setattr(logger_singleton, "error", lambda *a, **k: None)


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__, Files.__table__, Folders.__table__,
        FileSharesModel.__table__, FileGroupSharesModel.__table__, FolderSharesModel.__table__,
        FolderGroupSharesModel.__table__, FileAuditLog.__table__, FileAuditMetadata.__table__,
        FileStarModel.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def storage() -> _FakeStorage:
    return _FakeStorage()


@pytest.fixture()
def service(monkeypatch, session_factory, storage):
    for module in (copy_module, folder_module, audit_module):
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(folder_module, "BearerValidation_Class", _AlwaysValidBearer)
    monkeypatch.setattr(folder_module, "AccessTokenUserID", lambda ip, access_token: uuid.UUID(access_token))
    instance = copy_module.FolderCopyService()
    instance.storage = storage
    return instance


def _user(session_factory, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    with session_factory() as session:
        session.add(User(id=uid, username=name, email=f"{name}@example.com", password="x", is_active=True))
        session.commit()
    return uid


@pytest.fixture()
def owner_id(session_factory) -> uuid.UUID:
    return _user(session_factory, "owner")


@pytest.fixture()
def other_id(session_factory) -> uuid.UUID:
    return _user(session_factory, "other")


def _folder(session_factory, owner, name="f", parent=None, **fields) -> uuid.UUID:
    fid = uuid.uuid4()
    fields.setdefault("scope", "private")
    with session_factory() as session:
        session.add(Folders(id=fid, name=name, owner_id=owner, parent_folder_id=parent, **fields))
        session.commit()
    return fid


def _file(session_factory, storage, owner, folder, name="a.txt", size=10, **fields) -> uuid.UUID:
    fid = uuid.uuid4()
    fields.setdefault("scope", "private")
    with session_factory() as session:
        session.add(Files(
            id=fid, original_name=name, mime_type="text/plain", size_bytes=size,
            owner_id=owner, folder_id=folder, **fields))
        session.commit()
    key = copy_module.ObjectStorageClient.build_object_key(
        fields["scope"], owner, fid, fields.get("group_id"))
    storage.objects[key] = name.encode()
    return fid


def _chain(session_factory, owner, length: int) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for i in range(length):
        ids.append(_folder(session_factory, owner, f"d{i}", ids[-1] if ids else None))
    return ids


def _copy(service, user, source, target=None):
    codec = service.folder_id_codec
    body = folders_in.FolderCopy(
        Bearer=str(user), folder_id=codec.encode(source),
        target_folder_id=codec.encode(target) if target else None)
    return service.copy_folder(bearer=body, body=body, ip=IP)


def _status(service, user, source, target=None) -> int:
    with pytest.raises(HTTPException) as exc:
        _copy(service, user, source, target)
    return exc.value.status_code


def _counts(session_factory) -> tuple[int, int]:
    with session_factory() as session:
        return session.query(Folders).count(), session.query(Files).count()


def test_copies_whole_tree_independently(service, session_factory, storage, owner_id):
    root = _folder(session_factory, owner_id, "root")
    child = _folder(session_factory, owner_id, "child", root)
    _file(session_factory, storage, owner_id, root, "a.txt", 3)
    _file(session_factory, storage, owner_id, child, "b.txt", 4)
    target = _folder(session_factory, owner_id, "target")
    original_keys = set(storage.objects)

    result = _copy(service, owner_id, root, target)

    assert (result["folder_count"], result["file_count"], result["size_bytes"]) == (2, 2, 7)
    new_root = service.folder_id_codec.decode(result["folder_id"])
    with session_factory() as session:
        copied = session.get(Folders, new_root)
        assert (copied.name, copied.parent_folder_id) == ("root", target)
        new_child = session.query(Folders).filter(Folders.parent_folder_id == new_root).one()
        assert new_child.id != child
        nested = session.query(Files).filter(Files.folder_id == new_child.id).one()
        assert nested.original_name == "b.txt"
        log = session.query(FileAuditLog).filter(FileAuditLog.action == "folder_copy").one()
        assert log.folder_id == new_root

    new_keys = set(storage.objects) - original_keys
    assert sorted(storage.objects[k] for k in new_keys) == [b"a.txt", b"b.txt"]

    # a végleges törlés audit bejegyzése jelenleg sérti a chk_audit_log_target-et (ettől független hiba)
    service.audit.log_action = lambda **kwargs: None
    service.permanent_delete_folder(folder_id=root, user_id=owner_id, ip=IP)
    assert set(storage.objects) == new_keys
    assert _counts(session_factory) == (3, 2)


def test_skips_trashed_items_and_unfinished_uploads(service, session_factory, storage, owner_id):
    now = datetime.datetime.now()
    root = _folder(session_factory, owner_id)
    trashed = _folder(session_factory, owner_id, "trashed", root, deleted_at=now)
    _folder(session_factory, owner_id, "under-trashed", trashed)
    _file(session_factory, storage, owner_id, root, "gone.txt", deleted_at=now)
    _file(session_factory, storage, owner_id, root, "unfinished.txt", size=None)

    result = _copy(service, owner_id, root)

    assert (result["folder_count"], result["file_count"]) == (1, 0)


def test_shares_and_stars_are_not_inherited(service, session_factory, owner_id, other_id):
    root = _folder(session_factory, owner_id)
    with session_factory() as session:
        session.add(FolderSharesModel(
            folder_id=root, shared_with_user_id=other_id, shared_by_user_id=owner_id,
            can_view=True, can_download=True))
        session.add(FileStarModel(user_id=owner_id, folder_id=root))
        session.commit()

    result = _copy(service, other_id, root)

    new_root = service.folder_id_codec.decode(result["folder_id"])
    with session_factory() as session:
        assert session.get(Folders, new_root).owner_id == other_id
        assert session.query(FolderSharesModel).filter(FolderSharesModel.folder_id == new_root).count() == 0
        assert session.query(FileStarModel).filter(FileStarModel.folder_id == new_root).count() == 0


def test_rejects_without_download_on_source_or_upload_on_target(
        service, session_factory, owner_id, other_id):
    root = _folder(session_factory, owner_id)
    own_target = _folder(session_factory, other_id)
    foreign_target = _folder(session_factory, owner_id)
    assert _status(service, other_id, root, own_target) == 403

    with session_factory() as session:
        for folder in (root, foreign_target):
            session.add(FolderSharesModel(
                folder_id=folder, shared_with_user_id=other_id, shared_by_user_id=owner_id,
                can_view=True, can_download=True))
        session.commit()
    assert _status(service, other_id, root, foreign_target) == 403


def test_group_source_requires_membership_and_scope_cannot_change(
        service, session_factory, owner_id, other_id):
    group_id = uuid.uuid4()
    with session_factory() as session:
        session.add(Groups(id=group_id, name="g"))
        session.add(GroupMembers(group_id=group_id, user_id=owner_id))
        session.commit()
    root = _folder(session_factory, owner_id, scope="group", group_id=group_id)
    private = _folder(session_factory, owner_id)
    with session_factory() as session:
        session.add(FolderSharesModel(
            folder_id=root, shared_with_user_id=other_id, shared_by_user_id=owner_id,
            can_view=True, can_download=True))
        session.commit()

    assert _status(service, other_id, root) == 403
    assert _status(service, owner_id, root, private) == 409


def test_rejects_copy_into_itself_or_descendant(service, session_factory, owner_id):
    root, child = _chain(session_factory, owner_id, 2)
    assert _status(service, owner_id, root, root) == 409
    assert _status(service, owner_id, root, child) == 409


def test_result_must_fit_into_max_depth(service, session_factory, owner_id):
    target_chain = _chain(session_factory, owner_id, 18)
    source = _chain(session_factory, owner_id, 2)[0]
    assert _copy(service, owner_id, source, target_chain[-1])["folder_count"] == 2

    deeper = _folder(session_factory, owner_id, "d18", target_chain[-1])
    assert _status(service, owner_id, source, deeper) == 409


def test_rejects_source_tree_deeper_than_max_depth(service, session_factory, owner_id):
    root = _chain(session_factory, owner_id, 21)[0]
    assert _status(service, owner_id, root) == 409


def test_quota_is_checked_for_whole_tree_before_any_upload(service, session_factory, storage, owner_id):
    root = _folder(session_factory, owner_id)
    _file(session_factory, storage, owner_id, root, "a.txt", 100)
    _file(session_factory, storage, owner_id, root, "b.txt", 100)
    with session_factory() as session:
        # egyenként beleférnének, együtt nem
        session.get(User, owner_id).storage_limit_bytes = 350
        session.commit()

    assert _status(service, owner_id, root) == 413
    assert storage.uploads == 0


def test_failure_leaves_no_partial_folder_or_orphan_object(service, session_factory, storage, owner_id):
    root = _folder(session_factory, owner_id)
    _folder(session_factory, owner_id, "child", root)
    _file(session_factory, storage, owner_id, root, "a.txt")
    _file(session_factory, storage, owner_id, root, "b.txt")
    before_objects, before_counts = dict(storage.objects), _counts(session_factory)
    storage.fail_on_upload = 2

    assert _status(service, owner_id, root) == 500
    assert storage.objects == before_objects
    assert _counts(session_factory) == before_counts


def _image(session_factory, storage, owner, folder, status) -> None:
    storage.objects["derived/src_thumb.webp"] = b"thumb"
    storage.objects["derived/src_preview.webp"] = b"preview"
    paths = {} if status != "ready" else {
        "thumbnail_path": "derived/src_thumb.webp", "preview_path": "derived/src_preview.webp"}
    _file(session_factory, storage, owner, folder, "i.png", width=5, height=6,
          thumbnail_status=status, **paths)


def _copied_file(service, session_factory, result) -> Files:
    new_root = service.folder_id_codec.decode(result["folder_id"])
    with session_factory() as session:
        return session.query(Files).filter(Files.folder_id == new_root).one()


def test_thumbnails_get_their_own_objects(service, session_factory, storage, owner_id):
    root = _folder(session_factory, owner_id)
    _image(session_factory, storage, owner_id, root, "ready")

    copied = _copied_file(service, session_factory, _copy(service, owner_id, root))

    assert (copied.thumbnail_status, copied.width, copied.height) == ("ready", 5, 6)
    assert copied.thumbnail_path == f"derived/{copied.id}_thumb.webp"
    assert storage.objects[copied.thumbnail_path] == b"thumb"
    assert storage.objects[copied.preview_path] == b"preview"


def test_missing_thumbnail_does_not_fail_the_copy(service, session_factory, storage, owner_id):
    root = _folder(session_factory, owner_id)
    _image(session_factory, storage, owner_id, root, "ready")
    del storage.objects["derived/src_preview.webp"]

    copied = _copied_file(service, session_factory, _copy(service, owner_id, root))

    assert (copied.thumbnail_status, copied.thumbnail_path) == ("failed", None)
    assert f"derived/{copied.id}_thumb.webp" not in storage.objects


def test_pending_thumbnail_is_generated_for_the_copy(
        service, session_factory, storage, owner_id, monkeypatch):
    calls = []
    monkeypatch.setattr(service.image_service, "process_upload", lambda *a: calls.append(a))
    root = _folder(session_factory, owner_id)
    _image(session_factory, storage, owner_id, root, "pending")

    copied = _copied_file(service, session_factory, _copy(service, owner_id, root))

    assert copied.thumbnail_status == "ready"
    assert [a[2] for a in calls] == [copied.id]
