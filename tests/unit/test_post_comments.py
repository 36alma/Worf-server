"""Hozzászólások és reakciók: titkosítás, szálak, törlés, jogosultság, reakció-összesítés."""
import importlib
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import post_model  # noqa: E402
from models.post.post_comment import PostComment, PostReaction  # noqa: E402

c = importlib.import_module("services.post.utils.comment")
svc_module = importlib.import_module("services.post.comment")
PostCommentServices = svc_module.PostCommentServices

IP = "127.0.0.1"
ME, OTHER, AUTHOR = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine, tables=[post_model.Post.__table__, PostComment.__table__, PostReaction.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(c, "SessionLocal", factory)
    return factory


def _post(Session, **kw):
    kw.setdefault("status", "published")
    with Session() as s, s.begin():
        p = post_model.Post(title="t", content="c", is_global=True, category_id=None, author_id=AUTHOR, **kw)
        s.add(p)
        s.flush()
        return p.id


def _code(fn, *a, **kw):
    with pytest.raises(HTTPException) as exc:
        fn(*a, **kw)
    return exc.value.status_code


def test_content_is_encrypted_at_rest_and_roundtrips(Session):
    pid = _post(Session)
    cid = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="  Szia világ  ", parent_id=None)
    with Session() as s:
        assert "Szia" not in s.get(PostComment, cid).content
    total, items = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10)
    assert total == 1 and items[0].content == "Szia világ"


def test_content_validation(Session):
    pid = _post(Session)
    for bad in ("", "   ", "x" * 2001, "a\x00b"):
        assert _code(c.CreateComment, ip=IP, post_id=pid, author_id=ME, content=bad, parent_id=None) == 422


def test_thread_rules(Session):
    pid, other_post = _post(Session), _post(Session)
    top = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="top", parent_id=None)
    reply = c.CreateComment(ip=IP, post_id=pid, author_id=OTHER, content="reply", parent_id=top)
    assert _code(c.CreateComment, ip=IP, post_id=pid, author_id=ME, content="x", parent_id=reply) == 422  # csak 1 szint
    assert _code(c.CreateComment, ip=IP, post_id=other_post, author_id=ME, content="x", parent_id=top) == 404
    total, items = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10)
    assert total == 1 and [r.content for r in items[0].replies] == ["reply"]


def test_delete_wipes_content_and_keeps_thread(Session):
    pid = _post(Session)
    top = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="secret", parent_id=None)
    c.CreateComment(ip=IP, post_id=pid, author_id=OTHER, content="reply", parent_id=top)
    c.SetReaction(ip=IP, user_id=OTHER, post_id=pid, comment_id=top, emoji="like")
    assert c.DeleteComment(ip=IP, comment_id=top, user_id=ME) is True
    with Session() as s:
        assert s.get(PostComment, top).content != "secret" and s.query(PostReaction).count() == 0
    total, items = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10)
    assert total == 1 and items[0].deleted and items[0].content is None and items[0].author_id is None
    assert len(items[0].replies) == 1
    assert _code(c.DeleteComment, ip=IP, comment_id=top, user_id=ME) == 404
    assert _code(c.ModifyComment, ip=IP, comment_id=top, content="x") == 404


def test_deleted_comment_without_replies_is_hidden(Session):
    pid = _post(Session)
    top = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="x", parent_id=None)
    c.DeleteComment(ip=IP, comment_id=top, user_id=ME)
    assert c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10) == (0, [])


def test_modify_sets_edited_at(Session):
    pid = _post(Session)
    cid = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="a", parent_id=None)
    c.ModifyComment(ip=IP, comment_id=cid, content="b")
    _, items = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10)
    assert items[0].content == "b" and items[0].edited_at is not None


def test_pagination_of_top_level(Session):
    pid = _post(Session)
    for i in range(5):
        c.CreateComment(ip=IP, post_id=pid, author_id=ME, content=f"c{i}", parent_id=None)
    total, page2 = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=2, limit=2)
    assert total == 5 and [i.content for i in page2] == ["c2", "c3"]


def test_reactions(Session):
    pid = _post(Session)
    cid = c.CreateComment(ip=IP, post_id=pid, author_id=ME, content="x", parent_id=None)
    assert c.SetReaction(ip=IP, user_id=ME, post_id=pid, comment_id=None, emoji="like") is True
    assert c.SetReaction(ip=IP, user_id=ME, post_id=pid, comment_id=None, emoji="like") is False  # idempotens
    c.SetReaction(ip=IP, user_id=OTHER, post_id=pid, comment_id=None, emoji="like")
    c.SetReaction(ip=IP, user_id=ME, post_id=pid, comment_id=cid, emoji="love")
    assert c.GetPostReactionSummary(ip=IP, user_id=ME, post_id=pid) == ({"like": 2}, ["like"])
    _, items = c.GetComments(ip=IP, post_id=pid, user_id=ME, page_number=1, limit=10)
    assert items[0].reactions == {"love": 1} and items[0].my_reactions == ["love"]
    assert _code(c.SetReaction, ip=IP, user_id=ME, post_id=pid, comment_id=None, emoji="nope") == 422
    assert _code(c.SetReaction, ip=IP, user_id=ME, post_id=_post(Session), comment_id=cid, emoji="like") == 404
    assert c.RemoveReaction(ip=IP, user_id=ME, post_id=pid, comment_id=None, emoji="like") is True
    assert c.RemoveReaction(ip=IP, user_id=ME, post_id=pid, comment_id=None, emoji="like") is False


@pytest.fixture()
def service(Session, monkeypatch):
    monkeypatch.setattr(svc_module, "GetGroupMemberAllGroupFromUserID", lambda **kw: [])
    monkeypatch.setattr(svc_module.PostCommentServices, "_notify", classmethod(lambda cls, **kw: None))
    all_module = importlib.import_module("services.post.utils.get.all")
    monkeypatch.setattr(all_module, "SessionLocal", Session)
    return PostCommentServices


def test_service_create_rules(service, Session):
    off = _post(Session, comments_enabled=False)
    draft = _post(Session, status="draft")
    pid = _post(Session)
    assert _code(service.create_comment, ip=IP, user_id=ME, post_id=off, content="x") == 422
    assert _code(service.create_comment, ip=IP, user_id=ME, post_id=draft, content="x") == 403  # idegen vázlat
    assert _code(service.create_comment, ip=IP, user_id=ME, post_id=pid, content="x", scope="group") == 412  # group_id nélkül
    assert _code(service.create_comment, ip=IP, user_id=ME, post_id=pid, content="x",
                 scope="group", requester_group_id=uuid.uuid4()) == 422  # globális poszt csoportos végponton
    cid = service.create_comment(ip=IP, user_id=ME, post_id=pid, content="ok")
    assert service.decode_comment_id(IP, cid)


def test_service_modify_and_delete_permissions(service, Session, monkeypatch):
    pid = _post(Session)
    cid = service.decode_comment_id(IP, service.create_comment(ip=IP, user_id=ME, post_id=pid, content="x"))
    assert _code(service.modify_comment, ip=IP, user_id=OTHER, comment_id=cid, content="y") == 403
    monkeypatch.setattr(svc_module.PostServices, "_has_global_permission", classmethod(lambda cls, **kw: False))
    assert _code(service.delete_comment, ip=IP, user_id=OTHER, comment_id=cid) == 403
    assert service.delete_comment(ip=IP, user_id=AUTHOR, comment_id=cid) is True  # a poszt szerzője törölhet

    cid2 = service.decode_comment_id(IP, service.create_comment(ip=IP, user_id=ME, post_id=pid, content="x"))
    monkeypatch.setattr(svc_module.PostServices, "_has_global_permission", classmethod(lambda cls, **kw: True))
    assert service.delete_comment(ip=IP, user_id=OTHER, comment_id=cid2) is True  # *.delete.other joggal
    cid3 = service.decode_comment_id(IP, service.create_comment(ip=IP, user_id=ME, post_id=pid, content="x"))
    assert service.delete_comment(ip=IP, user_id=ME, comment_id=cid3) is True  # saját


def test_notify_targets(Session, monkeypatch):
    sent = []

    class FakeNotifier:
        def __init__(self, **kw):
            sent.append(kw)

        def with_context(self, **kw):
            pass

    import conf.notifiers.structures.post.post_comment_created as mod
    monkeypatch.setattr(mod, "PostCommentCreated", FakeNotifier)
    monkeypatch.setattr(svc_module, "Notifiers", lambda **kw: (lambda: _noop()))
    monkeypatch.setattr(svc_module, "GetUserFullName", lambda **kw: "Béla")
    monkeypatch.setattr(svc_module.asyncio, "run", lambda coro: None)
    db_post = MagicMock(author_id=AUTHOR, title="T", group_id=None, id=uuid.uuid4())
    PostCommentServices._notify(ip=IP, commenter_id=ME, db_post=db_post, parent_author_id=OTHER)
    assert [(k["receiver_user_id"], k["is_reply"]) for k in sent] == [(OTHER, True), (AUTHOR, False)]
    sent.clear()
    PostCommentServices._notify(ip=IP, commenter_id=AUTHOR, db_post=db_post, parent_author_id=None)
    assert sent == []  # a saját posztodhoz írt komment nem értesít


async def _noop():
    return None
