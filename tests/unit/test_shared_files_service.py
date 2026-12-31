"""SharedFilesService unit tesztjei: velem megosztott fájlok forrásokkal és szűrőkkel."""
import datetime
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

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

mod = importlib.import_module("services.files.shared_files_service")
files_in = importlib.import_module("schemas.IN.files")
IP = "127.0.0.1"


class _Valid:
    def __init__(self, bearer, ip):
        pass

    def __call__(self):
        return True


@pytest.fixture()
def sf():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__, Files.__table__,
        Folders.__table__, FileSharesModel.__table__, FileGroupSharesModel.__table__,
        FolderSharesModel.__table__, FolderGroupSharesModel.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, sf):
    monkeypatch.setattr(mod, "SessionLocal", sf)
    monkeypatch.setattr(mod, "BearerValidation_Class", _Valid)
    monkeypatch.setattr(mod, "AccessTokenUserID", lambda ip, access_token: uuid.UUID(access_token))
    return mod.SharedFilesService()


def _user(sf, name):
    uid = uuid.uuid4()
    with sf() as s:
        s.add(User(id=uid, username=name, email=f"{name}@x.com", password="x", is_active=True))
        s.commit()
    return uid


def _group(sf, name, members):
    gid = uuid.uuid4()
    with sf() as s:
        s.add(Groups(id=gid, name=name))
        s.flush()
        for m in members:
            s.add(GroupMembers(group_id=gid, user_id=m))
        s.commit()
    return gid


def _file(sf, owner, name="a.txt", mime="text/plain", scope="private", group_id=None):
    fid = uuid.uuid4()
    with sf() as s:
        s.add(Files(id=fid, original_name=name, mime_type=mime, size_bytes=5,
                    owner_id=owner, scope=scope, group_id=group_id))
        s.commit()
    return fid


def _q(service, me, **kw):
    gid = kw.pop("group_id", None)
    sharer = kw.pop("shared_by_user_id", None)
    body = files_in.SharedFilesList(
        Bearer=str(me),
        group_id=service.group_id_codec.encode(gid) if gid else None,
        shared_by_user_id=service.user_id_codec.encode(sharer) if sharer else None,
        **kw)
    return service.list_shared_files(
        bearer=body, ip=IP, offset=body.offset, limit=body.limit, source=body.source,
        group_id_raw=body.group_id, shared_by_raw=body.shared_by_user_id,
        shared_from=body.shared_from, shared_to=body.shared_to, q=body.q,
        mime_type=body.mime_type, sort=body.sort, order=body.order,
        include_own=body.include_own)


@pytest.fixture()
def world(sf, service):
    me, alice, bob = _user(sf, "me"), _user(sf, "alice"), _user(sf, "bob")
    g1 = _group(sf, "alpha", [me, alice])
    g2 = _group(sf, "beta", [me, bob])
    f_user = _file(sf, alice, "direct.pdf", "application/pdf")
    f_group = _file(sf, bob, "viaGroup.png", "image/png")
    _file(sf, alice, "scope.txt", scope="group", group_id=g1)
    _file(sf, alice, "mine-not-shared.txt")
    _file(sf, me, "own.txt")
    t1, t2 = datetime.datetime(2026, 1, 1), datetime.datetime(2026, 6, 1)
    with sf() as s:
        s.add(FileSharesModel(file_id=f_user, shared_with_user_id=me, shared_by_user_id=alice,
                              shared_at=t1))
        s.add(FileGroupSharesModel(file_id=f_group, group_id=g2, shared_by_user_id=bob,
                                   shared_at=t2, can_edit=True))
        s.commit()
    return dict(me=me, alice=alice, bob=bob, g1=g1, g2=g2)


def test_lists_all_sources_without_own_or_unshared(service, world):
    res = _q(service, world["me"])
    names = {f["original_name"]: f for f in res["files"]}
    assert set(names) == {"direct.pdf", "viaGroup.png", "scope.txt"}
    assert res["total"] == 3
    grp = names["viaGroup.png"]["sources"][0]
    assert grp["type"] == "group" and grp["group_name"] == "beta"
    assert grp["shared_by"]["username"] == "bob" and grp["can_edit"] is True
    assert names["direct.pdf"]["sources"][0]["type"] == "user"
    assert names["scope.txt"]["sources"][0]["type"] == "group_scope"
    assert {g["group_name"] for g in res["facets"]["groups"]} == {"alpha", "beta"}
    assert {u["username"] for u in res["facets"]["shared_by"]} == {"alice", "bob"}


def test_filters(service, world):
    me = world["me"]
    assert [f["original_name"] for f in _q(service, me, group_id=world["g2"])["files"]] == ["viaGroup.png"]
    assert [f["original_name"] for f in _q(service, me, source="user")["files"]] == ["direct.pdf"]
    assert [f["original_name"] for f in _q(service, me, shared_by_user_id=world["bob"])["files"]] == ["viaGroup.png"]
    assert [f["original_name"] for f in _q(service, me, mime_type="image/")["files"]] == ["viaGroup.png"]
    assert [f["original_name"] for f in _q(service, me, q="DIRECT")["files"]] == ["direct.pdf"]
    res = _q(service, me, shared_from=datetime.datetime(2026, 3, 1),
             shared_to=datetime.datetime(2026, 12, 1), source="group")
    assert [f["original_name"] for f in res["files"]] == ["viaGroup.png"]
    # a facet nem szűkül a szűrőkre
    assert len(res["facets"]["groups"]) == 2


def test_sort_and_paging(service, world):
    res = _q(service, world["me"], sort="name", order="asc", limit=2)
    assert [f["original_name"] for f in res["files"]] == ["direct.pdf", "scope.txt"]
    assert res["total"] == 3
    res2 = _q(service, world["me"], sort="name", order="asc", limit=2, offset=2)
    assert [f["original_name"] for f in res2["files"]] == ["viaGroup.png"]


def test_expired_share_hidden(service, sf, world):
    with sf() as s:
        for sh in s.query(FileSharesModel).all():
            sh.expiration_date = datetime.datetime(2020, 1, 1)
        s.commit()
    assert "direct.pdf" not in {f["original_name"] for f in _q(service, world["me"])["files"]}


def test_own_file_shared_to_my_group_is_listed(service, sf, world):
    me, g1 = world["me"], world["g1"]
    own = _file(sf, me, "mine-in-group.txt")
    with sf() as s:
        s.add(FileGroupSharesModel(file_id=own, group_id=g1, shared_by_user_id=me))
        s.commit()
    res = _q(service, me, group_id=g1)
    entry = {f["original_name"]: f for f in res["files"]}["mine-in-group.txt"]
    assert entry["is_owner"] is True
    assert entry["sources"][0]["type"] == "group" and entry["sources"][0]["group_name"] == "alpha"
    # include_own=false -> csak a nekem megosztottak
    names = {f["original_name"] for f in _q(service, me, include_own=False)["files"]}
    assert "mine-in-group.txt" not in names
    # nem csoportnak megosztott saját fájl továbbra sem szerepel
    assert "own.txt" not in {f["original_name"] for f in _q(service, me)["files"]}
