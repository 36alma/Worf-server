"""FileUploadService jogkor-tudatos hozzaferes-ellenorzesenek regressziós
tesztjei: a korabban jogkor-vak `_check_file_access` mostantol megkulonbozteti
a VIEW/DOWNLOAD-ot az EDIT/DELETE-tol, es a mappabol orokolt hozzaferest is
figyelembe veszi."""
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

upload_service_module = importlib.import_module("services.files.upload_service")
Capability = upload_service_module.Capability
FileUploadService = upload_service_module.FileUploadService

IP = "127.0.0.1"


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
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def db(session_factory):
    with session_factory() as session:
        yield session


def _make_user(db, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    db.add(User(id=uid, username=name, email=f"{name}@example.com", password="x", is_active=True))
    db.commit()
    return uid


def test_group_member_can_view_and_download_but_not_edit_or_delete(db):
    owner_id = _make_user(db, "owner")
    member_id = _make_user(db, "member")
    group_id = uuid.uuid4()
    db.add(Groups(id=group_id, name="csoport"))
    db.add(GroupMembers(group_id=group_id, user_id=member_id))
    db.commit()

    f = Files(
        id=uuid.uuid4(), original_name="a.txt", owner_id=owner_id,
        scope="group", group_id=group_id,
    )
    db.add(f)
    db.commit()
    db.refresh(f)

    # Ez korabban (jogkor-vak ellenorzes mellett) at is ment volna EDIT/DELETE-re -
    # a jogkor-tudatos verzio ezt szandekosan szigoritja.
    FileUploadService._check_file_access(f, member_id, db, IP, capability=Capability.VIEW)
    FileUploadService._check_file_access(f, member_id, db, IP, capability=Capability.DOWNLOAD)

    with pytest.raises(HTTPException) as exc:
        FileUploadService._check_file_access(f, member_id, db, IP, capability=Capability.EDIT)
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc:
        FileUploadService._check_file_access(f, member_id, db, IP, capability=Capability.DELETE)
    assert exc.value.status_code == 403


def test_owner_retains_full_access(db):
    owner_id = _make_user(db, "owner")
    f = Files(id=uuid.uuid4(), original_name="a.txt", owner_id=owner_id, scope="private")
    db.add(f)
    db.commit()
    db.refresh(f)

    for capability in Capability:
        FileUploadService._check_file_access(f, owner_id, db, IP, capability=capability)


def test_file_inherits_access_from_containing_folder(db):
    owner_id = _make_user(db, "owner")
    other_id = _make_user(db, "other")

    folder = Folders(id=uuid.uuid4(), name="mappa", owner_id=owner_id, scope="private")
    db.add(folder)
    db.commit()
    db.refresh(folder)

    db.add(FolderSharesModel(
        folder_id=folder.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True,
    ))
    f = Files(
        id=uuid.uuid4(), original_name="a.txt", owner_id=owner_id,
        scope="private", folder_id=folder.id,
    )
    db.add(f)
    db.commit()
    db.refresh(f)

    FileUploadService._check_file_access(f, other_id, db, IP, capability=Capability.VIEW)

    with pytest.raises(HTTPException) as exc:
        FileUploadService._check_file_access(f, other_id, db, IP, capability=Capability.DELETE)
    assert exc.value.status_code == 403


def test_unrelated_user_is_denied(db):
    owner_id = _make_user(db, "owner")
    other_id = _make_user(db, "other")
    f = Files(id=uuid.uuid4(), original_name="a.txt", owner_id=owner_id, scope="private")
    db.add(f)
    db.commit()
    db.refresh(f)

    with pytest.raises(HTTPException) as exc:
        FileUploadService._check_file_access(f, other_id, db, IP, capability=Capability.VIEW)
    assert exc.value.status_code == 403
