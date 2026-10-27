"""Bejegyzés címkék: létrehozás, scope-ellenőrzés, cserélő mentés, cover."""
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
from models.post.post_tag import PostTag, PostTagLink  # noqa: E402

tag = importlib.import_module("services.post.utils.tag")
cover_module = importlib.import_module("services.post.utils.get.tag_id_cover")

IP = "127.0.0.1"
USER = uuid.uuid4()
GROUP = uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine, tables=[post_model.Post.__table__, PostTag.__table__, PostTagLink.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(tag, "SessionLocal", factory)
    return factory


def _post(Session, **kw):
    with Session() as s, s.begin():
        p = post_model.Post(title="t", content="c", category_id=None, author_id=USER, **kw)
        s.add(p)
        s.flush()
        return p.id


def test_name_normalization():
    assert tag.normalize_tag_name(IP, "  Hír   Lap ") == ("Hír Lap", "hír lap")
    for bad in ("", "   ", "x" * 33, "a\x00b"):
        with pytest.raises(HTTPException) as exc:
            tag.normalize_tag_name(IP, bad)
        assert exc.value.status_code == 422


def test_duplicate_name_in_group_is_rejected_case_insensitively(Session):
    tag.CreatePostTag(ip=IP, name="Hír", group_id=GROUP, created_by=USER)
    with pytest.raises(HTTPException):
        tag.CreatePostTag(ip=IP, name="hír", group_id=GROUP, created_by=USER)
    # másik scope-ban ugyanaz a név szabad
    tag.CreatePostTag(ip=IP, name="Hír", group_id=uuid.uuid4(), created_by=USER)


def test_resolve_checks_scope_and_limit(Session):
    glob = tag.CreatePostTag(ip=IP, name="g", group_id=None, created_by=USER)
    grp = tag.CreatePostTag(ip=IP, name="c", group_id=GROUP, created_by=USER)
    assert tag.ResolvePostTags(ip=IP, tag_ids=[glob, glob], is_global=True, group_id=None) == [glob]
    assert tag.ResolvePostTags(ip=IP, tag_ids=[grp], is_global=False, group_id=GROUP) == [grp]
    for ids, is_global, gid in (([grp], True, None), ([glob], False, GROUP), ([grp], False, uuid.uuid4())):
        with pytest.raises(HTTPException) as exc:
            tag.ResolvePostTags(ip=IP, tag_ids=ids, is_global=is_global, group_id=gid)
        assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as exc:
        tag.ResolvePostTags(ip=IP, tag_ids=[uuid.uuid4()], is_global=True, group_id=None)
    assert exc.value.status_code == 404
    many = [tag.CreatePostTag(ip=IP, name=f"t{i}", group_id=None, created_by=USER) for i in range(11)]
    with pytest.raises(HTTPException):
        tag.ResolvePostTags(ip=IP, tag_ids=many, is_global=True, group_id=None)


def test_set_tags_replaces_and_reports_change(Session):
    a = tag.CreatePostTag(ip=IP, name="a", group_id=None, created_by=USER)
    b = tag.CreatePostTag(ip=IP, name="b", group_id=None, created_by=USER)
    pid = _post(Session, is_global=True)
    assert tag.SetPostTags(ip=IP, post_id=pid, tag_ids=[a, b]) is True
    assert tag.SetPostTags(ip=IP, post_id=pid, tag_ids=[b, a]) is False
    assert tag.SetPostTags(ip=IP, post_id=pid, tag_ids=[b]) is True
    assert [name for _, name in tag.GetTagsOfPost(ip=IP, post_id=pid)] == ["b"]
    assert tag.SetPostTags(ip=IP, post_id=pid, tag_ids=[]) is True
    assert tag.GetTagsOfPost(ip=IP, post_id=pid) == []


def test_delete_tag_removes_links_and_respects_scope(Session):
    a = tag.CreatePostTag(ip=IP, name="a", group_id=GROUP, created_by=USER)
    pid = _post(Session, is_global=False, group_id=GROUP)
    tag.SetPostTags(ip=IP, post_id=pid, tag_ids=[a])
    with pytest.raises(HTTPException) as exc:  # rossz scope-ból nem törölhető
        tag.DeletePostTag(ip=IP, tag_id=a, group_id=None)
    assert exc.value.status_code == 404
    assert tag.DeletePostTag(ip=IP, tag_id=a, group_id=GROUP) is True
    assert tag.GetTagsOfPost(ip=IP, post_id=pid) == []
    assert tag.GetPostTags(ip=IP, group_id=GROUP) == []


def test_tag_cover_roundtrip_and_isolated_from_post_cover():
    cover = cover_module.PostTagIDCover()
    tid = uuid.uuid4()
    assert cover.decode(IP, cover.encode(tid)) == tid
    post_cover = importlib.import_module("services.post.utils.get.post_id_cover").PostIDCover()
    with pytest.raises(HTTPException):
        cover.decode(IP, post_cover.encode(tid))
