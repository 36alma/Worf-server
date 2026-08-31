"""FileMutationService unit tesztjei: atnevezes, mozgatas (scope-vedelem),
masolas (valodi storage-duplikatum + kvota-ellenorzes)."""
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

mutation_module = importlib.import_module("services.files.file_mutation_service")
audit_service_module = importlib.import_module("services.files.audit_service")
files_in = importlib.import_module("schemas.IN.files")

IP = "127.0.0.1"


class _AlwaysValidBearer:
    def __init__(self, bearer, ip):
        pass

    def __call__(self):
        return True


def _access_token_user_id(ip, access_token):
    return uuid.UUID(access_token)


@pytest.fixture(autouse=True)
def _silence_auth_log(monkeypatch):
    monkeypatch.setattr(logger_singleton, "auth", lambda *a, **k: None)


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__,
        Files.__table__, Folders.__table__,
        FileSharesModel.__table__, FileGroupSharesModel.__table__,
        FolderSharesModel.__table__, FolderGroupSharesModel.__table__,
        FileAuditLog.__table__, FileAuditMetadata.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    monkeypatch.setattr(mutation_module, "SessionLocal", session_factory)
    monkeypatch.setattr(audit_service_module, "SessionLocal", session_factory)
    monkeypatch.setattr(mutation_module, "BearerValidation_Class", _AlwaysValidBearer)
    monkeypatch.setattr(mutation_module, "AccessTokenUserID", _access_token_user_id)
    svc = mutation_module.FileMutationService()
    # Nincs valodi MinIO a teszthez - a masolas byte-atviteli reszet mockoljuk.
    monkeypatch.setattr(svc.storage, "download_bytes", lambda key: b"payload")
    monkeypatch.setattr(svc.storage, "upload_bytes", lambda *a, **k: None)
    return svc


def _bearer(model_cls, user_id: uuid.UUID, **fields):
    return model_cls(Bearer=str(user_id), **fields)


def _make_user(session_factory, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    with session_factory() as session:
        session.add(User(
            id=uid, username=name, email=f"{name}@example.com",
            password="x", is_active=True))
        session.commit()
    return uid


@pytest.fixture()
def owner_id(session_factory) -> uuid.UUID:
    return _make_user(session_factory, "owner")


@pytest.fixture()
def other_id(session_factory) -> uuid.UUID:
    return _make_user(session_factory, "other")


def _make_file(
    session_factory, owner_id, size_bytes=100, scope="private", group_id=None, folder_id=None,
):
    fid = uuid.uuid4()
    with session_factory() as session:
        session.add(Files(
            id=fid, original_name="orig.txt", mime_type="text/plain", size_bytes=size_bytes,
            owner_id=owner_id, scope=scope, group_id=group_id, folder_id=folder_id,
        ))
        session.commit()
    return fid


# ----------------------------------------------------------------------
# rename
# ----------------------------------------------------------------------

def test_rename_file_by_owner(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    body = _bearer(
        files_in.FileRename, owner_id,
        file_id=service.file_id_codec.encode(file_id), name="new-name.txt")

    result = service.rename_file(bearer=body, body=body, ip=IP)

    assert result["original_name"] == "new-name.txt"
    with session_factory() as session:
        assert session.get(Files, file_id).original_name == "new-name.txt"


def test_rename_file_denied_for_non_owner_without_edit(service, owner_id, other_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    body = _bearer(
        files_in.FileRename, other_id,
        file_id=service.file_id_codec.encode(file_id), name="hacked.txt")

    with pytest.raises(HTTPException) as exc:
        service.rename_file(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 403


# ----------------------------------------------------------------------
# move
# ----------------------------------------------------------------------

def test_move_file_into_own_folder(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    folder_id = uuid.uuid4()
    with session_factory() as session:
        session.add(Folders(id=folder_id, name="dest", owner_id=owner_id, scope="private"))
        session.commit()

    body = _bearer(
        files_in.FileMove, owner_id,
        file_id=service.file_id_codec.encode(file_id),
        target_folder_id=service.folder_id_codec.encode(folder_id))
    result = service.move_file(bearer=body, body=body, ip=IP)

    assert service.folder_id_codec.decode(result["folder_id"]) == folder_id
    with session_factory() as session:
        assert session.get(Files, file_id).folder_id == folder_id


def test_move_file_rejects_scope_mismatch_target_folder(
    service, owner_id, session_factory,
):
    file_id = _make_file(session_factory, owner_id, scope="private")
    group_id = uuid.uuid4()
    with session_factory() as session:
        session.add(Groups(id=group_id, name="g"))
        session.add(GroupMembers(group_id=group_id, user_id=owner_id))
        folder_id = uuid.uuid4()
        session.add(Folders(id=folder_id, name="g-folder", owner_id=owner_id,
                             scope="group", group_id=group_id))
        session.commit()

    body = _bearer(
        files_in.FileMove, owner_id,
        file_id=service.file_id_codec.encode(file_id),
        target_folder_id=service.folder_id_codec.encode(folder_id))

    with pytest.raises(HTTPException) as exc:
        service.move_file(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 409


# ----------------------------------------------------------------------
# copy
# ----------------------------------------------------------------------

def test_copy_file_creates_new_row_with_new_owner(service, owner_id, other_id, session_factory):
    """`other_id` csak VIEW/DOWNLOAD joggal masolhat egy private fajlt, amit
    a tulajdonos megosztott vele - a masolat uj sor lesz, `other_id` a
    tulajdonosa."""
    file_id = _make_file(session_factory, owner_id, size_bytes=42)
    with session_factory() as session:
        session.add(FileSharesModel(
            file_id=file_id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
            can_view=True, can_download=True,
        ))
        session.commit()

    body = _bearer(files_in.FileCopy, other_id, file_id=service.file_id_codec.encode(file_id))
    result = service.copy_file(bearer=body, body=body, ip=IP)

    new_file_id = service.file_id_codec.decode(result["file_id"])
    assert new_file_id != file_id
    with session_factory() as session:
        new_file = session.get(Files, new_file_id)
        assert new_file.owner_id == other_id
        assert new_file.size_bytes == 42
        assert new_file.original_name == "orig.txt"


def test_copy_file_rejects_without_download_capability(service, owner_id, other_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    body = _bearer(files_in.FileCopy, other_id, file_id=service.file_id_codec.encode(file_id))

    with pytest.raises(HTTPException) as exc:
        service.copy_file(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 403


def test_copy_file_rejects_when_target_owner_quota_exceeded(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id, size_bytes=1000)
    with session_factory() as session:
        # A meglevo fajl (1000 byte) onmagaban belefer, de egy tovabbi
        # masolat (+1000 byte) mar tullepne a limitet - ez igazolja, hogy a
        # kvota-ellenorzes a masolando meret hozzaadasaval szamol.
        session.get(User, owner_id).storage_limit_bytes = 1500
        session.commit()

    body = _bearer(files_in.FileCopy, owner_id, file_id=service.file_id_codec.encode(file_id))

    with pytest.raises(HTTPException) as exc:
        service.copy_file(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 413
