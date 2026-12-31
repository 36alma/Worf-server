"""FolderService unit tesztjei: letrehozas, atnevezes/athelyezes, rekurziv
(puha) torles fuggetlen visszaallitassal, es megosztas delegalasi szabalyai."""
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

folder_service_module = importlib.import_module("services.files.folder_service")
audit_service_module = importlib.import_module("services.files.audit_service")
folders_in = importlib.import_module("schemas.IN.folders")
access_control = importlib.import_module("services.files.access_control")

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
    """Lasd test_access_control.py - a logger.auth() I/O-jat izoláljuk."""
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
        FileStarModel.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    monkeypatch.setattr(folder_service_module, "SessionLocal", session_factory)
    monkeypatch.setattr(audit_service_module, "SessionLocal", session_factory)
    monkeypatch.setattr(folder_service_module, "BearerValidation_Class", _AlwaysValidBearer)
    monkeypatch.setattr(folder_service_module, "AccessTokenUserID", _access_token_user_id)
    return folder_service_module.FolderService()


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


@pytest.fixture()
def third_id(session_factory) -> uuid.UUID:
    return _make_user(session_factory, "third")


@pytest.fixture()
def group_id(session_factory, owner_id) -> uuid.UUID:
    gid = uuid.uuid4()
    with session_factory() as session:
        session.add(Groups(id=gid, name="Teszt csoport"))
        session.add(GroupMembers(group_id=gid, user_id=owner_id))
        session.commit()
    return gid


def _bearer(model_cls, user_id: uuid.UUID, **fields):
    return model_cls(Bearer=str(user_id), **fields)


def _create_root(service, owner_id, name="root"):
    body = _bearer(folders_in.FolderCreate, owner_id, name=name, scope="private")
    return service.create_folder(bearer=body, body=body, ip=IP)


def _create_child(service, owner_id, parent_folder_id_encoded, name="child"):
    body = _bearer(
        folders_in.FolderCreate, owner_id, name=name, scope="private",
        parent_folder_id=parent_folder_id_encoded)
    return service.create_folder(bearer=body, body=body, ip=IP)


# ----------------------------------------------------------------------
# create_folder
# ----------------------------------------------------------------------

def test_create_root_folder(service, owner_id):
    result = _create_root(service, owner_id)

    assert result["name"] == "root"
    assert result["scope"] == "private"
    assert result["parent_folder_id"] is None
    decoded = service.folder_id_codec.decode(result["folder_id"])
    assert isinstance(decoded, uuid.UUID)


def test_create_nested_folder(service, owner_id):
    root = _create_root(service, owner_id)
    child = _create_child(service, owner_id, root["folder_id"])

    assert child["parent_folder_id"] == root["folder_id"]


def test_create_folder_rejects_scope_mismatch_with_parent(service, owner_id, group_id):
    root = _create_root(service, owner_id)  # private scope

    body = _bearer(
        folders_in.FolderCreate, owner_id, name="child", scope="group",
        parent_folder_id=root["folder_id"], group_id=service.group_id_codec.encode(group_id))
    with pytest.raises(HTTPException) as exc:
        service.create_folder(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 409


def test_create_folder_rejects_when_max_depth_exceeded(service, owner_id):
    current = _create_root(service, owner_id, name="depth-0")
    for i in range(1, access_control.MAX_FOLDER_DEPTH):
        current = _create_child(service, owner_id, current["folder_id"], name=f"depth-{i}")

    with pytest.raises(HTTPException) as exc:
        _create_child(service, owner_id, current["folder_id"], name="too-deep")
    assert exc.value.status_code == 409


# ----------------------------------------------------------------------
# rename / move
# ----------------------------------------------------------------------

def _create_chain(service, owner_id, length: int) -> list[str]:
    ids = [_create_root(service, owner_id)["folder_id"]]
    for i in range(1, length):
        ids.append(_create_child(service, owner_id, ids[-1], name=f"depth-{i}")["folder_id"])
    return ids


def _move(service, owner_id, folder_id, new_parent_id):
    body = _bearer(
        folders_in.FolderMove, owner_id, folder_id=folder_id, new_parent_folder_id=new_parent_id)
    return service.move_folder(bearer=body, body=body, ip=IP)


def test_move_folder_allows_subtree_that_exactly_fits(service, owner_id):
    target = _create_chain(service, owner_id, access_control.MAX_FOLDER_DEPTH - 2)[-1]
    moved = _create_chain(service, owner_id, 2)[0]

    assert _move(service, owner_id, moved, target)["parent_folder_id"] == target


@pytest.mark.parametrize("trashed", [False, True])
def test_move_folder_counts_whole_subtree_depth(service, owner_id, trashed):
    """A kukában lévő almappa is számít: visszaállítva a helyén jelenik meg."""
    target = _create_chain(service, owner_id, access_control.MAX_FOLDER_DEPTH - 2)[-1]
    moved = _create_chain(service, owner_id, 3)
    if trashed:
        body = _bearer(folders_in.FolderDelete, owner_id, folder_id=moved[-1])
        service.delete_folder(bearer=body, body=body, ip=IP)

    with pytest.raises(HTTPException) as exc:
        _move(service, owner_id, moved[0], target)
    assert exc.value.status_code == 409


def test_move_folder_to_root_is_allowed_for_deepest_subtree(service, owner_id):
    ids = _create_chain(service, owner_id, access_control.MAX_FOLDER_DEPTH)

    assert _move(service, owner_id, ids[1], None)["parent_folder_id"] is None

def test_rename_folder(service, owner_id):
    root = _create_root(service, owner_id)
    body = _bearer(folders_in.FolderRename, owner_id, folder_id=root["folder_id"], name="uj-nev")

    result = service.rename_folder(bearer=body, body=body, ip=IP)

    assert result["name"] == "uj-nev"
    meta_body = _bearer(folders_in.FolderMetadataRequest, owner_id, folder_id=root["folder_id"])
    meta = service.get_folder_metadata(bearer=meta_body, body=meta_body, ip=IP)
    assert meta["name"] == "uj-nev"


def test_move_folder_rejects_cycle(service, owner_id):
    root = _create_root(service, owner_id)
    child = _create_child(service, owner_id, root["folder_id"])

    body = _bearer(
        folders_in.FolderMove, owner_id, folder_id=root["folder_id"],
        new_parent_folder_id=child["folder_id"])

    with pytest.raises(HTTPException) as exc:
        service.move_folder(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 409


def test_move_folder_to_new_root_parent(service, owner_id):
    a = _create_root(service, owner_id, name="a")
    b = _create_root(service, owner_id, name="b")

    body = _bearer(
        folders_in.FolderMove, owner_id, folder_id=b["folder_id"],
        new_parent_folder_id=a["folder_id"])
    result = service.move_folder(bearer=body, body=body, ip=IP)

    assert result["parent_folder_id"] == a["folder_id"]


# ----------------------------------------------------------------------
# delete / restore (kaszkadolt torles, fuggetlen visszaallitas)
# ----------------------------------------------------------------------

def test_delete_folder_cascades_to_subfolder_and_file_independent_restore(
    service, owner_id, session_factory,
):
    root = _create_root(service, owner_id)
    child = _create_child(service, owner_id, root["folder_id"])

    root_id = service.folder_id_codec.decode(root["folder_id"])
    child_id = service.folder_id_codec.decode(child["folder_id"])

    file_id = uuid.uuid4()
    with session_factory() as session:
        session.add(Files(
            id=file_id, original_name="f.txt", owner_id=owner_id,
            scope="private", folder_id=child_id,
        ))
        session.commit()

    delete_body = _bearer(folders_in.FolderDelete, owner_id, folder_id=root["folder_id"])
    service.delete_folder(bearer=delete_body, body=delete_body, ip=IP)

    with session_factory() as session:
        assert session.get(Folders, root_id).deleted_at is not None
        assert session.get(Folders, child_id).deleted_at is not None
        assert session.get(Files, file_id).deleted_at is not None

    # A gyoker visszaallitasa NEM allitja vissza a korabban vele egyutt
    # (kaszkadoltan) torolt almappat/fajlt.
    service.restore_folder(folder_id=root_id, user_id=owner_id, ip=IP)

    with session_factory() as session:
        assert session.get(Folders, root_id).deleted_at is None
        assert session.get(Folders, child_id).deleted_at is not None
        assert session.get(Files, file_id).deleted_at is not None


# ----------------------------------------------------------------------
# Sharing / delegation
# ----------------------------------------------------------------------

def test_owner_can_share_folder_with_user(service, owner_id, other_id):
    root = _create_root(service, owner_id)
    body = _bearer(
        folders_in.FolderShareWithUser, owner_id,
        folder_id=root["folder_id"], target_user_id=service.user_id_codec.encode(other_id),
        can_view=True, can_download=True,
    )
    result = service.share_folder_with_user(
        bearer=body, folder_id_encoded=body.folder_id,
        target_user_id_raw=body.target_user_id, ip=IP,
        can_view=body.can_view, can_download=body.can_download,
    )
    assert result["can_view"] is True


def test_non_owner_without_share_capability_cannot_reshare(
    service, owner_id, other_id, third_id,
):
    root = _create_root(service, owner_id)
    # `other` csak view/download jogot kap, can_share=False
    service.share_folder_with_user(
        bearer=_bearer(folders_in.FolderShareWithUser, owner_id, folder_id=root["folder_id"],
                       target_user_id=service.user_id_codec.encode(other_id)),
        folder_id_encoded=root["folder_id"],
        target_user_id_raw=service.user_id_codec.encode(other_id),
        ip=IP, can_view=True, can_download=True, can_share=False,
    )

    with pytest.raises(HTTPException) as exc:
        service.share_folder_with_user(
            bearer=_bearer(folders_in.FolderShareWithUser, other_id, folder_id=root["folder_id"],
                           target_user_id=service.user_id_codec.encode(third_id)),
            folder_id_encoded=root["folder_id"],
            target_user_id_raw=service.user_id_codec.encode(third_id),
            ip=IP, can_view=True,
        )
    assert exc.value.status_code == 403


def test_delegate_cannot_grant_capability_it_lacks(service, owner_id, other_id, third_id):
    root = _create_root(service, owner_id)
    # `other` view/download + can_share jogot kap, de EDIT-et nem.
    service.share_folder_with_user(
        bearer=_bearer(folders_in.FolderShareWithUser, owner_id, folder_id=root["folder_id"],
                       target_user_id=service.user_id_codec.encode(other_id)),
        folder_id_encoded=root["folder_id"],
        target_user_id_raw=service.user_id_codec.encode(other_id),
        ip=IP, can_view=True, can_download=True, can_share=True,
    )

    with pytest.raises(HTTPException) as exc:
        service.share_folder_with_user(
            bearer=_bearer(folders_in.FolderShareWithUser, other_id, folder_id=root["folder_id"],
                           target_user_id=service.user_id_codec.encode(third_id)),
            folder_id_encoded=root["folder_id"],
            target_user_id_raw=service.user_id_codec.encode(third_id),
            ip=IP, can_view=True, can_edit=True,
        )
    assert exc.value.status_code == 403


def test_delegate_can_grant_subset_of_own_capabilities(service, owner_id, other_id, third_id):
    root = _create_root(service, owner_id)
    service.share_folder_with_user(
        bearer=_bearer(folders_in.FolderShareWithUser, owner_id, folder_id=root["folder_id"],
                       target_user_id=service.user_id_codec.encode(other_id)),
        folder_id_encoded=root["folder_id"],
        target_user_id_raw=service.user_id_codec.encode(other_id),
        ip=IP, can_view=True, can_download=True, can_share=True,
    )

    result = service.share_folder_with_user(
        bearer=_bearer(folders_in.FolderShareWithUser, other_id, folder_id=root["folder_id"],
                       target_user_id=service.user_id_codec.encode(third_id)),
        folder_id_encoded=root["folder_id"],
        target_user_id_raw=service.user_id_codec.encode(third_id),
        ip=IP, can_view=True, can_download=False,
    )
    assert result["can_view"] is True
    assert result["can_download"] is False


def test_permanent_delete_folder_is_audited(service, owner_id, session_factory):
    """A törölt mappára az audit sor nem hivatkozhat (kaszkádolva eltűnne), ezért az azonosító metaadatban van."""
    root = _create_root(service, owner_id)
    folder_id = service.folder_id_codec.decode(root["folder_id"])

    service.permanent_delete_folder(folder_id=folder_id, user_id=owner_id, ip=IP)

    with session_factory() as session:
        assert session.get(Folders, folder_id) is None
        entry = session.query(FileAuditLog).filter(FileAuditLog.action == "folder_permanent_delete").one()
        assert (entry.user_id, entry.file_id, entry.folder_id) == (owner_id, None, None)
        assert {m.key: m.value for m in entry.metadata_entries} == {"folder_id": str(folder_id)}


def _add_file(session_factory, owner_id, folder_id) -> None:
    with session_factory() as session:
        session.add(Files(
            id=uuid.uuid4(), original_name="kep.png", mime_type="image/png", size_bytes=1,
            owner_id=owner_id, scope="private", folder_id=folder_id))
        session.commit()


def _list(service, user_id, folder_id=None):
    body = _bearer(folders_in.FolderList, user_id, folder_id=folder_id)
    return service.list_folder_contents(body, body, IP)


def test_shared_folder_recipient_sees_nested_content(service, session_factory, owner_id, other_id):
    root = _create_root(service, owner_id)["folder_id"]
    child = _create_child(service, owner_id, root)["folder_id"]
    _add_file(session_factory, owner_id, service.folder_id_codec.decode(child))
    body = _bearer(folders_in.FolderShareWithUser, owner_id, folder_id=root,
                   target_user_id=service.user_id_codec.encode(other_id))
    service.share_folder_with_user(body, root, body.target_user_id, IP)

    assert [f["name"] for f in _list(service, other_id, root)["subfolders"]] == ["child"]
    assert [f["original_name"] for f in _list(service, other_id, child)["files"]] == ["kep.png"]


def test_private_root_still_lists_only_own_items(service, session_factory, owner_id, other_id):
    _create_root(service, owner_id)
    _add_file(session_factory, owner_id, None)

    result = _list(service, other_id)

    assert (result["subfolder_total"], result["file_total"]) == (0, 0)


def test_unshared_folder_stays_hidden(service, owner_id, other_id):
    root = _create_root(service, owner_id)["folder_id"]

    with pytest.raises(HTTPException) as error:
        _list(service, other_id, root)

    assert error.value.status_code == 403


@pytest.mark.parametrize("can_share", [True, False])
def test_listing_reports_inherited_share_right(service, session_factory, owner_id, other_id, can_share):
    root = _create_root(service, owner_id)["folder_id"]
    child = _create_child(service, owner_id, root)["folder_id"]
    _add_file(session_factory, owner_id, service.folder_id_codec.decode(child))
    body = _bearer(folders_in.FolderShareWithUser, owner_id, folder_id=root,
                   target_user_id=service.user_id_codec.encode(other_id), can_share=can_share)
    service.share_folder_with_user(body, root, body.target_user_id, IP, can_share=can_share)

    [subfolder] = _list(service, other_id, root)["subfolders"]
    [file] = _list(service, other_id, child)["files"]
    metadata_body = _bearer(folders_in.FolderMetadataRequest, other_id, folder_id=child)
    metadata = service.get_folder_metadata(metadata_body, metadata_body, IP)

    assert (subfolder["can_share"], file["can_share"], metadata["can_share"]) == (can_share,) * 3


def test_owner_listing_can_share(service, session_factory, owner_id):
    _create_root(service, owner_id)
    _add_file(session_factory, owner_id, None)

    result = _list(service, owner_id)

    assert result["subfolders"][0]["can_share"] is True
    assert result["files"][0]["can_share"] is True
