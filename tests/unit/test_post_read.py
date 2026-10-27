"""Olvasottság: jelölés, olvasatlan számláló, olvasók listája."""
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

from db.base import Base  # noqa: E402
from models import post_model  # noqa: E402
from models.post.post_read import PostRead  # noqa: E402

read = importlib.import_module("services.post.utils.read")
post_service = importlib.import_module("services.post.post")
all_module = importlib.import_module("services.post.utils.get.all")
PostServices = post_service.PostServices

IP = "127.0.0.1"
ME = uuid.uuid4()
OTHER = uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__, PostRead.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    for module in (read, post_service, all_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    monkeypatch.setattr(post_service, "GetGroupMemberAllGroupFromUserID", lambda **kw: [])
    return factory


def _add(Session, author=OTHER, **kw):
    kw.setdefault("status", "published")
    with Session() as s, s.begin():
        p = post_model.Post(title="t", content="c", is_global=True, category_id=None, author_id=author, **kw)
        s.add(p)
        s.flush()
        return p.id


def test_mark_is_idempotent(Session):
    a, b = _add(Session), _add(Session)
    assert read.MarkPostsRead(ip=IP, user_id=ME, post_ids=[a, b, a]) == 2
    assert read.MarkPostsRead(ip=IP, user_id=ME, post_ids=[a, b]) == 0
    assert read.GetReadPostIds(ip=IP, user_id=ME, post_ids=[a, b, uuid.uuid4()]) == {a, b}
    assert read.GetReadPostIds(ip=IP, user_id=OTHER, post_ids=[a]) == set()


def test_service_mark_read_rules(Session):
    pub = _add(Session)
    own = _add(Session, author=ME)
    draft = _add(Session, status="draft", author=ME)
    foreign_draft = _add(Session, status="draft")
    assert PostServices.mark_read(ip=IP, user_id=ME, post_ids=[pub, own]) == 1  # a sajátot kihagyja
    for pid, code in ((draft, 422), (foreign_draft, 403)):
        with pytest.raises(HTTPException) as exc:
            PostServices.mark_read(ip=IP, user_id=ME, post_ids=[pid])
        assert exc.value.status_code == code
    with pytest.raises(HTTPException) as exc:
        PostServices.mark_read(ip=IP, user_id=ME, post_ids=[])
    assert exc.value.status_code == 422


def test_unread_count(Session):
    a, b = _add(Session), _add(Session)
    _add(Session)
    _add(Session, author=ME)                                    # saját: nem számít
    _add(Session, status="draft")                               # nem publikált: nem számít
    _add(Session, expires_at=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5))  # lejárt
    assert PostServices.get_unread_count(ip=IP, user_id=ME, scope="global") == 3
    PostServices.mark_read(ip=IP, user_id=ME, post_ids=[a, b])
    assert PostServices.get_unread_count(ip=IP, user_id=ME, scope="global") == 1
    # OTHER számára csak ME egyetlen publikált posztja olvasatlan (a többit ő írta)
    assert PostServices.get_unread_count(ip=IP, user_id=OTHER, scope="global") == 1


def test_readers_pagination(Session):
    pid = _add(Session)
    users = [uuid.uuid4() for _ in range(3)]
    for u in users:
        read.MarkPostsRead(ip=IP, user_id=u, post_ids=[pid])
    total, rows = read.GetPostReaders(ip=IP, post_id=pid, page_number=1, limit=2)
    assert total == 3 and len(rows) == 2
    total, rows = read.GetPostReaders(ip=IP, post_id=pid, page_number=2, limit=2)
    assert total == 3 and len(rows) == 1
