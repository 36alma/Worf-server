"""Az access_control modul (fajl/mappa jogkor-szamitas es orokles) unit tesztjei."""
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

access_control = importlib.import_module("services.files.access_control")
Capability = access_control.Capability

IP = "127.0.0.1"


@pytest.fixture(autouse=True)
def _silence_auth_log(monkeypatch):
    """A logger.auth() a valos /var/log/worf/auth.log-ba ir - teszt-sandboxban
    ez irasi jog hianyaban elszallhat, ezert a PermissionDeniedError altal
    hivott naplozast itt no-op-ra csereljuk (a HTTPException viselkedese
    valtozatlan marad, csak az I/O mellekhatast izoláljuk)."""
    monkeypatch.setattr(logger_singleton, "auth", lambda *a, **k: None)


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__,
        Files.__table__, Folders.__table__,
        FileSharesModel.__table__, FileGroupSharesModel.__table__,
        FolderSharesModel.__table__, FolderGroupSharesModel.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


def _make_user(session, suffix: str) -> uuid.UUID:
    user_id = uuid.uuid4()
    session.add(User(
        id=user_id, username=f"user-{suffix}", email=f"{suffix}@example.com",
        password="x", is_active=True,
    ))
    return user_id


@pytest.fixture()
def db(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture()
def owner_id(db):
    uid = _make_user(db, "owner")
    db.commit()
    return uid


@pytest.fixture()
def other_id(db):
    uid = _make_user(db, "other")
    db.commit()
    return uid


@pytest.fixture()
def group_id(db):
    gid = uuid.uuid4()
    db.add(Groups(id=gid, name="Teszt csoport"))
    db.commit()
    return gid


def _add_member(db, group_id: uuid.UUID, user_id: uuid.UUID) -> None:
    db.add(GroupMembers(group_id=group_id, user_id=user_id))
    db.commit()


def _make_file(db, owner_id, scope="private", group_id=None, folder_id=None) -> Files:
    f = Files(
        id=uuid.uuid4(), original_name="a.txt", owner_id=owner_id,
        scope=scope, group_id=group_id, folder_id=folder_id,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


def _make_folder(db, owner_id, scope="private", group_id=None, parent_folder_id=None) -> Folders:
    folder = Folders(
        id=uuid.uuid4(), name="mappa", owner_id=owner_id,
        scope=scope, group_id=group_id, parent_folder_id=parent_folder_id,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


# ----------------------------------------------------------------------
# Owner bypass
# ----------------------------------------------------------------------

def test_owner_has_full_capabilities_on_file(db, owner_id):
    f = _make_file(db, owner_id)
    caps = access_control.file_effective_capabilities(db, f, owner_id)
    assert caps == set(Capability)


def test_owner_has_full_capabilities_on_folder(db, owner_id):
    folder = _make_folder(db, owner_id)
    caps = access_control.folder_effective_capabilities(db, folder, owner_id)
    assert caps == set(Capability)


def test_unrelated_user_has_no_capabilities(db, owner_id, other_id):
    f = _make_file(db, owner_id)
    assert access_control.file_effective_capabilities(db, f, other_id) == set()


# ----------------------------------------------------------------------
# Group-scope implicit access (view/download only)
# ----------------------------------------------------------------------

def test_group_scope_member_gets_view_and_download_only(db, owner_id, other_id, group_id):
    _add_member(db, group_id, other_id)
    f = _make_file(db, owner_id, scope="group", group_id=group_id)

    assert access_control.has_file_capability(db, f, other_id, Capability.VIEW)
    assert access_control.has_file_capability(db, f, other_id, Capability.DOWNLOAD)
    assert not access_control.has_file_capability(db, f, other_id, Capability.EDIT)
    assert not access_control.has_file_capability(db, f, other_id, Capability.DELETE)


def test_group_scope_non_member_gets_nothing(db, owner_id, other_id, group_id):
    f = _make_file(db, owner_id, scope="group", group_id=group_id)
    assert access_control.file_effective_capabilities(db, f, other_id) == set()


# ----------------------------------------------------------------------
# Direct shares (user / group)
# ----------------------------------------------------------------------

def test_direct_user_share_grants_only_requested_flags(db, owner_id, other_id):
    f = _make_file(db, owner_id)
    db.add(FileSharesModel(
        file_id=f.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True, can_edit=True,
        can_delete=False, can_share=False,
    ))
    db.commit()

    caps = access_control.file_effective_capabilities(db, f, other_id)
    assert caps == {Capability.VIEW, Capability.DOWNLOAD, Capability.EDIT}


def test_direct_group_share_grants_flags_via_membership(db, owner_id, other_id, group_id):
    f = _make_file(db, owner_id)
    _add_member(db, group_id, other_id)
    db.add(FileGroupSharesModel(
        file_id=f.id, group_id=group_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True, can_share=True,
    ))
    db.commit()

    caps = access_control.file_effective_capabilities(db, f, other_id)
    assert caps == {Capability.VIEW, Capability.DOWNLOAD, Capability.SHARE}


def test_expired_share_is_excluded(db, owner_id, other_id):
    f = _make_file(db, owner_id)
    past = datetime.datetime.now() - datetime.timedelta(days=1)
    db.add(FileSharesModel(
        file_id=f.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True, expiration_date=past,
    ))
    db.commit()

    assert access_control.file_effective_capabilities(db, f, other_id) == set()


def test_future_expiration_still_grants_access(db, owner_id, other_id):
    f = _make_file(db, owner_id)
    future = datetime.datetime.now() + datetime.timedelta(days=1)
    db.add(FileSharesModel(
        file_id=f.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True, expiration_date=future,
    ))
    db.commit()

    assert Capability.VIEW in access_control.file_effective_capabilities(db, f, other_id)


# ----------------------------------------------------------------------
# Folder inheritance
# ----------------------------------------------------------------------

def test_file_inherits_capability_from_its_folder(db, owner_id, other_id):
    folder = _make_folder(db, owner_id)
    db.add(FolderSharesModel(
        folder_id=folder.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True,
    ))
    db.commit()

    f = _make_file(db, owner_id, folder_id=folder.id)

    caps = access_control.file_effective_capabilities(db, f, other_id)
    assert Capability.VIEW in caps
    assert Capability.DOWNLOAD in caps
    assert Capability.EDIT not in caps


def test_grandchild_folder_inherits_from_grandparent(db, owner_id, other_id):
    grandparent = _make_folder(db, owner_id)
    db.add(FolderSharesModel(
        folder_id=grandparent.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True, can_edit=True,
    ))
    db.commit()

    parent = _make_folder(db, owner_id, parent_folder_id=grandparent.id)
    child = _make_folder(db, owner_id, parent_folder_id=parent.id)

    caps = access_control.folder_effective_capabilities(db, child, other_id)
    assert caps == {Capability.VIEW, Capability.DOWNLOAD, Capability.EDIT}


def test_own_folder_share_and_ancestor_share_are_unioned(db, owner_id, other_id):
    parent = _make_folder(db, owner_id)
    db.add(FolderSharesModel(
        folder_id=parent.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=True,
    ))
    child = _make_folder(db, owner_id, parent_folder_id=parent.id)
    db.add(FolderSharesModel(
        folder_id=child.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
        can_view=True, can_download=False, can_edit=True,
    ))
    db.commit()

    caps = access_control.folder_effective_capabilities(db, child, other_id)
    assert caps == {Capability.VIEW, Capability.DOWNLOAD, Capability.EDIT}


def test_get_folder_ancestors_orders_from_parent_to_root(db, owner_id):
    root = _make_folder(db, owner_id)
    mid = _make_folder(db, owner_id, parent_folder_id=root.id)
    leaf = _make_folder(db, owner_id, parent_folder_id=mid.id)

    ancestors = access_control.get_folder_ancestors(db, leaf)
    assert [a.id for a in ancestors] == [mid.id, root.id]


def test_get_folder_ancestors_stops_on_self_reference_cycle(db, owner_id):
    """Defenziv ellenorzes: egy (rendellenesen) onmagara mutato lanc sem
    okozhat vegtelen ciklust."""
    a = _make_folder(db, owner_id)
    b = _make_folder(db, owner_id, parent_folder_id=a.id)
    a.parent_folder_id = b.id
    db.commit()
    db.refresh(a)

    ancestors = access_control.get_folder_ancestors(db, a)
    assert len(ancestors) <= access_control.MAX_FOLDER_DEPTH


# ----------------------------------------------------------------------
# Delegation (assert_can_delegate)
# ----------------------------------------------------------------------

def test_assert_can_delegate_requires_share_capability():
    effective = {Capability.VIEW, Capability.DOWNLOAD}
    with pytest.raises(HTTPException) as exc:
        access_control.assert_can_delegate(effective, {"can_view": True}, IP)
    assert exc.value.status_code == 403


def test_assert_can_delegate_rejects_escalation():
    effective = {Capability.VIEW, Capability.SHARE}
    with pytest.raises(HTTPException) as exc:
        access_control.assert_can_delegate(effective, {"can_edit": True}, IP)
    assert exc.value.status_code == 403


def test_assert_can_delegate_allows_subset_of_own_capabilities():
    effective = {Capability.VIEW, Capability.EDIT, Capability.SHARE}
    # Nem szabad kivetelt dobnia
    access_control.assert_can_delegate(
        effective, {"can_view": True, "can_edit": True}, IP)


def test_bulk_share_right_matches_effective_capabilities(db, owner_id, other_id, group_id):
    """A listákhoz használt tömeges lekérdezés ugyanazt mondja, mint a megosztáskor futó ellenőrzés."""
    _add_member(db, group_id, other_id)
    past = datetime.datetime.now() - datetime.timedelta(days=1)

    shared_root = _make_folder(db, owner_id)
    nested = _make_folder(db, owner_id, parent_folder_id=shared_root.id)
    view_only = _make_folder(db, owner_id)
    expired = _make_folder(db, owner_id)
    via_group = _make_folder(db, owner_id)
    group_scope = _make_folder(db, owner_id, scope="group", group_id=group_id)
    own = _make_folder(db, other_id)
    db.add_all([
        FolderSharesModel(folder_id=shared_root.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
                          can_share=True),
        FolderSharesModel(folder_id=view_only.id, shared_with_user_id=other_id, shared_by_user_id=owner_id),
        FolderSharesModel(folder_id=expired.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
                          can_share=True, expiration_date=past),
        FolderGroupSharesModel(folder_id=via_group.id, group_id=group_id, shared_by_user_id=owner_id,
                               can_share=True),
    ])
    folders = [shared_root, nested, view_only, expired, via_group, group_scope, own]
    files = [_make_file(db, owner_id, folder_id=folder.id) for folder in folders]
    direct = _make_file(db, owner_id)
    direct_group = _make_file(db, owner_id)
    unrelated = _make_file(db, owner_id)
    db.add_all([
        FileSharesModel(file_id=direct.id, shared_with_user_id=other_id, shared_by_user_id=owner_id,
                        can_share=True),
        FileGroupSharesModel(file_id=direct_group.id, group_id=group_id, shared_by_user_id=owner_id,
                             can_share=True),
    ])
    db.commit()
    files += [direct, direct_group, unrelated]

    share = access_control.Capability.SHARE
    expected_folders = {f.id for f in folders if share in access_control.folder_effective_capabilities(db, f, other_id)}
    expected_files = {f.id for f in files if share in access_control.file_effective_capabilities(db, f, other_id)}

    assert expected_folders == {shared_root.id, nested.id, via_group.id, own.id}
    assert access_control.shareable_among_folders(db, folders, other_id) == expected_folders
    assert access_control.shareable_file_ids(db, files, other_id) == expected_files
    assert {direct.id, direct_group.id} <= expected_files
    assert unrelated.id not in expected_files
