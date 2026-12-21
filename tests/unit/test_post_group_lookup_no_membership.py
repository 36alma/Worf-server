"""Csoporttagság nélküli felhasználó: a halott `except RecordNotFoundError` ágak helyett
`raise_if_empty=False` / 404-szűrés. A hamis függvény a valódi viselkedést másolja:
üres találatnál HTTPException(404)-et dob, ha `raise_if_empty` igaz."""
import importlib
import uuid

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

post_mod = importlib.import_module("services.post.post")
comment_mod = importlib.import_module("services.post.comment")

IP = "127.0.0.1"
UID = uuid.uuid4()


class _Stop(Exception):
    pass


def _fake_members(ip, user_id, raise_if_empty=True):
    if raise_if_empty:
        raise HTTPException(status_code=404, detail="Record not found.")
    return []


@pytest.fixture(autouse=True)
def _patch(monkeypatch):
    monkeypatch.setattr(post_mod, "GetGroupMemberAllGroupFromUserID", _fake_members)
    monkeypatch.setattr(comment_mod, "GetGroupMemberAllGroupFromUserID", _fake_members)


def _capture_groups(monkeypatch, name, seen):
    def fn(*a, **kw):
        seen.append(kw.get("user_groups", kw.get("user_group")))
        raise _Stop()
    monkeypatch.setattr(post_mod.PostServices, name, staticmethod(fn))


def test_unread_count_without_groups(monkeypatch):
    seen = []
    _capture_groups(monkeypatch, "_build_panel_filters", seen)
    with pytest.raises(_Stop):
        post_mod.PostServices.get_unread_count(ip=IP, user_id=UID)
    assert seen == [[]]


def test_mark_read_without_groups(monkeypatch):
    seen = []
    monkeypatch.setattr(post_mod, "GetAllParameter", lambda ip, post_id: object())
    _capture_groups(monkeypatch, "_validate_get_access", seen)
    with pytest.raises(_Stop):
        post_mod.PostServices.mark_read(ip=IP, user_id=UID, post_ids=[uuid.uuid4()])
    assert seen == [[]]


def test_get_post_without_groups(monkeypatch):
    seen = []
    monkeypatch.setattr(post_mod, "GetAllParameter", lambda ip, post_id: object())
    _capture_groups(monkeypatch, "_validate_get_access", seen)
    with pytest.raises(_Stop):
        post_mod.PostServices.get_post(ip=IP, user_id=UID, post_id=uuid.uuid4())
    assert seen == [[]]


def test_panel_without_groups(monkeypatch):
    seen = []
    _capture_groups(monkeypatch, "_build_panel_filters", seen)
    with pytest.raises(_Stop):
        post_mod.PostServices.GetPostPanel(ip=IP, user_id=UID, page_number=1, load_post_number=10)
    assert seen == [[]]


def test_authorize_posts_without_groups(monkeypatch):
    monkeypatch.setattr(post_mod.PostServices, "_has_global_permission", staticmethod(lambda **kw: False))

    def session_stop():
        raise _Stop()
    monkeypatch.setattr(post_mod, "SessionLocal", session_stop)
    with pytest.raises(_Stop):  # a csoportlekérdezésen túljutott, a DB-ig eljutott
        post_mod.PostServices._authorize_posts(
            ip=IP, user_id=UID, post_ids=[uuid.uuid4()], scope="all", in_trash=False)


def test_comment_load_post_without_groups(monkeypatch):
    seen = []

    class _Post:
        is_global = True
        status = "published"
    monkeypatch.setattr(comment_mod, "GetAllParameter", lambda ip, post_id: _Post())

    def fn(**kw):
        seen.append(kw["user_groups"])
        raise _Stop()
    monkeypatch.setattr(comment_mod.PostServices, "_validate_get_access", staticmethod(fn))
    with pytest.raises(_Stop):
        comment_mod.PostCommentServices._load_post(
            ip=IP, user_id=UID, post_id=uuid.uuid4(), scope="global",
            requester_group_id=None, need_published=True)
    assert seen == [[]]


class _Post:
    category_id = uuid.uuid4()


def test_resolve_category_name_missing_category_is_none(monkeypatch):
    def gone(**kw):
        raise HTTPException(status_code=404, detail="Record not found.")
    monkeypatch.setattr(post_mod, "GetPostCategory", gone)
    assert post_mod.PostServices._resolve_category_name(ip=IP, db_post=_Post()) is None


def test_resolve_category_name_other_errors_propagate(monkeypatch):
    def boom(**kw):
        raise HTTPException(status_code=500, detail="x")
    monkeypatch.setattr(post_mod, "GetPostCategory", boom)
    with pytest.raises(HTTPException) as exc:
        post_mod.PostServices._resolve_category_name(ip=IP, db_post=_Post())
    assert exc.value.status_code == 500
