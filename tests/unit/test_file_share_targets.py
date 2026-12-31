"""FileShareTargetService unit tesztjei: kikkel és milyen jogkörökkel oszthatok meg egy fájlt."""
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
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.group.group_permissions_model import GroupPermissions  # noqa: E402
from models.group.group_role_permission_model import GroupRolePermission  # noqa: E402
from models.files.files import Files  # noqa: E402
from models.files.folders import Folders  # noqa: E402
from models.files.files_shares import FileSharesModel  # noqa: E402
from models.files.file_group_shares import FileGroupSharesModel  # noqa: E402
from models.files.folder_shares import FolderSharesModel  # noqa: E402
from models.files.folder_group_shares import FolderGroupSharesModel  # noqa: E402

target_module = importlib.import_module("services.files.share_target_service")
share_module = importlib.import_module("services.files.share_service")
files_in = importlib.import_module("schemas.IN.files")
folders_in = importlib.import_module("schemas.IN.folders")

IP = "127.0.0.1"


class _AlwaysValidBearer:
    def __init__(self, bearer, ip):
        pass

    def __call__(self):
        return True


@pytest.fixture(autouse=True)
def _silence_auth_log(monkeypatch):
    monkeypatch.setattr(logger_singleton, "auth", lambda *a, **k: None)


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupRoles.__table__, GroupMembers.__table__,
        GroupPermissions.__table__, GroupRolePermission.__table__,
        Files.__table__, Folders.__table__,
        FileSharesModel.__table__, FileGroupSharesModel.__table__,
        FolderSharesModel.__table__, FolderGroupSharesModel.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    monkeypatch.setattr(target_module, "SessionLocal", session_factory)
    monkeypatch.setattr(share_module, "BearerValidation_Class", _AlwaysValidBearer)
    monkeypatch.setattr(
        share_module, "AccessTokenUserID", lambda ip, access_token: uuid.UUID(access_token))
    return target_module.FileShareTargetService()


def _user(sf, name):
    uid = uuid.uuid4()
    with sf() as s:
        s.add(User(id=uid, username=name, email=f"{name}@example.com", password="x", is_active=True))
        s.commit()
    return uid


def _group(sf, name, members: dict[uuid.UUID, list[str]]):
    """members: {user_id: [group permission nevek]} - mindenkinek külön szerepkör."""
    gid = uuid.uuid4()
    with sf() as s:
        s.add(Groups(id=gid, name=name))
        for uid, perms in members.items():
            role = GroupRoles(id=uuid.uuid4(), group_id=gid, name=f"r-{uid}")
            s.add(role)
            s.flush()
            for perm in perms:
                p = s.query(GroupPermissions).filter(GroupPermissions.name == perm).first()
                if p is None:
                    p = GroupPermissions(id=uuid.uuid4(), name=perm)
                    s.add(p)
                    s.flush()
                s.add(GroupRolePermission(group_role_id=role.id, group_permission_id=p.id))
            s.add(GroupMembers(group_id=gid, user_id=uid, group_role_id=role.id))
        s.commit()
    return gid


def _file(sf, owner_id):
    fid = uuid.uuid4()
    with sf() as s:
        s.add(Files(
            id=fid, original_name="a.txt", mime_type="text/plain", size_bytes=1,
            owner_id=owner_id, scope="private"))
        s.commit()
    return fid


def _body(service, user_id, file_id):
    return files_in.FileShareTargets(Bearer=str(user_id), file_id=service.file_id_codec.encode(file_id))


FULL = ["group.file.read", "group.file.upload", "group.file.share"]


def test_group_targets_intersection_and_hidden_groups(service, session_factory):
    me = _user(session_factory, "me")
    g_full = _group(session_factory, "full", {me: FULL})
    g_view = _group(session_factory, "view", {me: ["group.file.read"]})
    _group(session_factory, "none", {me: []})
    f = _file(session_factory, me)

    body = _body(service, me, f)
    res = service.list_group_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)
    by_name = {g["group_name"]: g for g in res["groups"]}

    assert set(by_name) == {"full", "view"}
    assert by_name["view"]["can_view"] and by_name["view"]["can_download"]
    assert not by_name["view"]["can_edit"] and not by_name["view"]["can_delete"]
    assert not by_name["view"]["can_share"]
    assert all(by_name["full"][k] for k in (
        "can_view", "can_download", "can_edit", "can_delete", "can_share"))
    assert service.group_id_codec.decode(by_name["view"]["group_id"]) == g_view
    assert service.group_id_codec.decode(by_name["full"]["group_id"]) == g_full


def test_group_targets_limited_by_own_file_capabilities(service, session_factory):
    owner = _user(session_factory, "owner")
    me = _user(session_factory, "me")
    _group(session_factory, "g", {me: FULL})
    f = _file(session_factory, owner)
    with session_factory() as s:
        s.add(FileSharesModel(
            file_id=f, shared_with_user_id=me, shared_by_user_id=owner,
            can_view=True, can_download=True, can_share=True, can_edit=False, can_delete=False))
        s.commit()

    body = _body(service, me, f)
    res = service.list_group_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)

    g = res["groups"][0]
    assert g["can_view"] and g["can_download"] and g["can_share"]
    assert not g["can_edit"] and not g["can_delete"]


def test_group_targets_requires_share_capability(service, session_factory):
    owner = _user(session_factory, "owner")
    me = _user(session_factory, "me")
    _group(session_factory, "g", {me: FULL})
    f = _file(session_factory, owner)

    body = _body(service, me, f)
    with pytest.raises(Exception) as exc:
        service.list_group_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)
    assert getattr(exc.value, "status_code", None) == 403


def test_group_targets_marks_already_shared(service, session_factory):
    me = _user(session_factory, "me")
    g = _group(session_factory, "g", {me: FULL})
    f = _file(session_factory, me)
    with session_factory() as s:
        s.add(FileGroupSharesModel(file_id=f, group_id=g, shared_by_user_id=me))
        s.commit()

    body = _body(service, me, f)
    res = service.list_group_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)
    assert res["groups"][0]["already_shared"] is True


def test_user_targets_use_my_rights_in_shared_group(service, session_factory):
    me = _user(session_factory, "me")
    bob = _user(session_factory, "bob")
    carol = _user(session_factory, "carol")
    _group(session_factory, "view-only", {me: ["group.file.read"], bob: FULL})
    _group(session_factory, "full", {me: FULL, bob: [], carol: []})
    _group(session_factory, "no-rights", {me: [], carol: FULL})
    dave = _user(session_factory, "dave")
    _group(session_factory, "other", {dave: FULL})
    f = _file(session_factory, me)

    body = _body(service, me, f)
    res = service.list_user_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)
    by_name = {u["username"]: u for u in res["users"]}

    assert set(by_name) == {"bob", "carol"}  # saját magam és idegenek nincsenek benne
    # bob két közös csoportban: view-only + full -> unió = minden
    assert by_name["bob"]["can_edit"] and by_name["bob"]["can_share"]
    assert {g["group_name"] for g in by_name["bob"]["groups"]} == {"view-only", "full"}
    # carol csak a "full" csoportban közös, a "no-rights"-ban nincs jogom -> nem számít
    assert [g["group_name"] for g in by_name["carol"]["groups"]] == ["full"]
    assert by_name["carol"]["can_edit"]


def test_own_group_of_group_scope_file_is_not_a_target(service, session_factory):
    me = _user(session_factory, "me")
    bob = _user(session_factory, "bob")
    g_own = _group(session_factory, "own", {me: FULL, bob: FULL})
    _group(session_factory, "other", {me: FULL})
    f = uuid.uuid4()
    with session_factory() as s:
        s.add(Files(
            id=f, original_name="a.txt", mime_type="text/plain", size_bytes=1,
            owner_id=me, scope="group", group_id=g_own))
        s.commit()

    body = _body(service, me, f)
    groups = service.list_group_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)["groups"]
    users = service.list_user_targets(bearer=body, file_id_encoded=body.file_id, ip=IP)["users"]

    assert [g["group_name"] for g in groups] == ["other"]
    assert users == []  # bob csak a saját csoporton keresztül lenne elérhető


def test_share_list_revoke_roundtrip_uses_encoded_group_id(service, session_factory, monkeypatch):
    """A list/share válasz group_id-ja közvetlenül használható a revoke-nál
    (korábban nyers UUID volt -> revoke 422), és a share nem dob DetachedInstanceError-t."""
    me = _user(session_factory, "me")
    g = _group(session_factory, "teszt", {me: FULL})
    f = _file(session_factory, me)
    share = service.share_service
    monkeypatch.setattr(share_module, "SessionLocal", session_factory)
    monkeypatch.setattr(share_module.FileAuditService, "log_action", lambda *a, **k: None)
    fid = service.file_id_codec.encode(f)

    out = share.share_with_group(
        bearer=None, file_id_encoded=fid, group_id_raw=service.group_id_codec.encode(g),
        ip=IP, user_id=me)
    assert out["group_name"] == "teszt"
    assert service.group_id_codec.decode(out["group_id"]) == g

    listed = share.list_group_shares(bearer=None, file_id_encoded=fid, ip=IP, user_id=me)
    entry = listed["groups"][0]
    assert service.group_id_codec.decode(entry["group_id"]) == g

    revoked = share.revoke_group_share(
        bearer=None, file_id_encoded=fid, group_id_raw=entry["group_id"], ip=IP, user_id=me)
    assert revoked["status"] == "revoked"
    assert share.list_group_shares(bearer=None, file_id_encoded=fid, ip=IP, user_id=me)["groups"] == []


def _folder(sf, owner_id, parent_id=None, deleted=False):
    fid = uuid.uuid4()
    with sf() as s:
        s.add(Folders(
            id=fid, name=f"d-{fid}", owner_id=owner_id, scope="private", parent_folder_id=parent_id,
            deleted_at=datetime.datetime.now() if deleted else None))
        s.commit()
    return fid


def _folder_body(service, user_id, folder_id):
    return folders_in.FolderShareTargets(
        Bearer=str(user_id), folder_id=service.folder_id_codec.encode(folder_id))


def test_nested_folder_lists_groups_with_upload_flag(service, session_factory):
    me = _user(session_factory, "me")
    gid = _group(session_factory, "team", {me: ["group.file.read", "group.file.upload"]})
    root = _folder(session_factory, me)
    nested = _folder(session_factory, me, parent_id=_folder(session_factory, me, parent_id=root))
    with session_factory() as s:
        s.add(FolderGroupSharesModel(folder_id=nested, group_id=gid, shared_by_user_id=me))
        s.commit()

    body = _folder_body(service, me, nested)
    result = service.list_folder_group_targets(body, body.folder_id, IP)

    [group] = result["groups"]
    assert result["folder_id"] == body.folder_id
    assert group["already_shared"] is True
    assert (group["can_view"], group["can_upload"], group["can_share"]) == (True, True, False)


def test_folder_user_targets_contain_group_members(service, session_factory):
    me = _user(session_factory, "me")
    mate = _user(session_factory, "mate")
    _group(session_factory, "team", {me: ["group.file.read"], mate: []})

    body = _folder_body(service, me, _folder(session_factory, me))
    [user] = service.list_folder_user_targets(body, body.folder_id, IP)["users"]

    assert user["username"] == "mate"
    assert user["can_upload"] is False
    assert user["groups"][0]["can_upload"] is False


def test_folder_targets_require_share_right(service, session_factory):
    owner = _user(session_factory, "owner")
    stranger = _user(session_factory, "stranger")
    body = _folder_body(service, stranger, _folder(session_factory, owner))

    with pytest.raises(HTTPException) as error:
        service.list_folder_group_targets(body, body.folder_id, IP)

    assert error.value.status_code == 403


def test_trashed_folder_is_not_found(service, session_factory):
    me = _user(session_factory, "me")
    body = _folder_body(service, me, _folder(session_factory, me, deleted=True))

    with pytest.raises(HTTPException) as error:
        service.list_folder_group_targets(body, body.folder_id, IP)

    assert error.value.status_code == 404


def test_file_response_has_no_upload_flag(service, session_factory):
    me = _user(session_factory, "me")
    _group(session_factory, "team", {me: ["group.file.upload"]})
    body = _body(service, me, _file(session_factory, me))

    [group] = service.list_group_targets(body, body.file_id, IP)["groups"]

    assert "can_upload" not in group
