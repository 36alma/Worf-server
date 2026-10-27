"""Verziótörténet: mentés módosítás előtt, megőrzés, jogosultság, visszaállítás."""
import importlib
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import post_model  # noqa: E402
from models.post.post_revision import PostRevision  # noqa: E402

rev = importlib.import_module("services.post.utils.revision")
modify_module = importlib.import_module("services.post.utils.modify.post")
all_module = importlib.import_module("services.post.utils.get.all")
post_module = importlib.import_module("services.post.post")
svc_module = importlib.import_module("services.post.revision")
Svc = svc_module.PostRevisionServices

IP = "127.0.0.1"
AUTHOR, OTHER = uuid.uuid4(), uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__, PostRevision.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    for module in (rev, modify_module, all_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setattr(post_module, "ResolvePostTags", lambda **kw: [])
    monkeypatch.setattr(svc_module, "GetUserFullName", lambda **kw: "Béla")
    return factory


def _post(Session, title="v0", content="c0"):
    with Session() as s, s.begin():
        p = post_model.Post(
            title=title, content=content, is_global=True, category_id=None, author_id=AUTHOR, status="published")
        s.add(p)
        s.flush()
        return p.id


def _revs(Session, pid):
    with Session() as s:
        return [(r.version, r.title, r.content, r.changed_by) for r in
                s.query(PostRevision).filter_by(post_id=pid).order_by(PostRevision.version)]


def test_snapshot_before_change_only_when_text_differs(Session):
    pid = _post(Session)
    modify_module.ModifyPost(ip=IP, post_id=pid, title="v0", content="c0", editor_id=AUTHOR)  # azonos: nincs verzió
    modify_module.ModifyPost(ip=IP, post_id=pid, is_global=True, editor_id=AUTHOR)             # nem szöveg: nincs verzió
    assert _revs(Session, pid) == []
    modify_module.ModifyPost(ip=IP, post_id=pid, title="v1", editor_id=AUTHOR)
    modify_module.ModifyPost(ip=IP, post_id=pid, content="c2", editor_id=OTHER)
    assert _revs(Session, pid) == [(1, "v0", "c0", AUTHOR), (2, "v1", "c0", OTHER)]


def test_keeps_only_last_20_versions(Session):
    pid = _post(Session)
    for i in range(1, 26):
        modify_module.ModifyPost(ip=IP, post_id=pid, title=f"t{i}", editor_id=AUTHOR)
    versions = [r[0] for r in _revs(Session, pid)]
    assert versions == list(range(6, 26)) and len(versions) == rev.MAX_REVISIONS


def test_list_and_get(Session):
    pid = _post(Session)
    for i in range(3):
        modify_module.ModifyPost(ip=IP, post_id=pid, content=f"c{i + 1}", editor_id=AUTHOR)
    total, items = rev.ListRevisions(ip=IP, post_id=pid, page_number=1, limit=2)
    assert total == 3 and [i.version for i in items] == [3, 2]
    assert rev.GetRevision(ip=IP, post_id=pid, version=1).content == "c0"
    with pytest.raises(HTTPException) as exc:
        rev.GetRevision(ip=IP, post_id=pid, version=99)
    assert exc.value.status_code == 404


def test_service_authorization(Session, monkeypatch):
    pid = _post(Session)
    modify_module.ModifyPost(ip=IP, post_id=pid, content="c1", editor_id=AUTHOR)
    assert Svc.get_revision(ip=IP, user_id=AUTHOR, post_id=pid, version=1)["content"] == "c0"
    listing = Svc.list_revisions(ip=IP, user_id=AUTHOR, post_id=pid, page_number=1, limit=20)
    assert "content" not in listing["revisions"][0] and listing["total_revisions"] == 1  # type: ignore[index]
    monkeypatch.setattr(post_module.PostServices, "_has_global_permission", classmethod(lambda cls, **kw: False))
    with pytest.raises(HTTPException) as exc:
        Svc.get_revision(ip=IP, user_id=OTHER, post_id=pid, version=1)
    assert exc.value.status_code == 403
    monkeypatch.setattr(post_module.PostServices, "_has_global_permission", classmethod(lambda cls, **kw: True))
    assert Svc.get_revision(ip=IP, user_id=OTHER, post_id=pid, version=1)["title"] == "v0"


def test_restore_creates_new_version_of_current_state(Session):
    pid = _post(Session, title="a", content="x")
    modify_module.ModifyPost(ip=IP, post_id=pid, title="b", content="y", editor_id=AUTHOR)   # v1 = (a, x)
    changes = Svc.restore_revision(ip=IP, user_id=AUTHOR, post_id=pid, version=1)
    assert changes
    with Session() as s:
        row = s.get(post_model.Post, pid)
        assert (row.title, row.content) == ("a", "x")
    assert [(r[0], r[1], r[2]) for r in _revs(Session, pid)] == [(1, "a", "x"), (2, "b", "y")]
    # a már aktuális állapot visszaállítása nem hoz létre újabb verziót
    Svc.restore_revision(ip=IP, user_id=AUTHOR, post_id=pid, version=1)
    assert len(_revs(Session, pid)) == 2
