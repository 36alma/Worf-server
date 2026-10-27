"""Bejegyzés lejárat: validáció, archiválás, panel-szűrés."""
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

archive_module = importlib.import_module("services.post.utils.modify.archive_expired")
modify_module = importlib.import_module("services.post.utils.modify.post")
PostServices = importlib.import_module("services.post.post").PostServices

IP = "127.0.0.1"
USER = uuid.uuid4()
UTC = datetime.timezone.utc


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(archive_module, "SessionLocal", factory)
    monkeypatch.setattr(modify_module, "SessionLocal", factory)
    return factory


def _in(hours):
    return datetime.datetime.now(UTC) + datetime.timedelta(hours=hours)


def _add(Session, **kw):
    with Session() as s, s.begin():
        p = post_model.Post(
            title="t", content="c", is_global=True, category_id=None, author_id=USER, **kw)
        s.add(p)
        s.flush()
        return p.id


def _row(Session, pid):
    with Session() as s:
        return s.get(post_model.Post, pid)


def _expiry(**kw):
    args = dict(ip=IP, expires_at=None, status="published", publish_at=None)
    args.update(kw)
    PostServices._validate_expiry(**args)


def test_expiry_validation():
    _expiry(expires_at=_in(24))
    _expiry()
    for kw in (
        dict(expires_at=_in(-1)),                                    # múltbeli
        dict(expires_at=datetime.datetime(2099, 1, 1)),              # időzóna nélkül
        dict(expires_at=_in(24), publish_at=_in(48)),                # a publikálás előtt jár le
        dict(current_expires_at=_in(-1)),                            # lejárt poszt visszapublikálása
    ):
        with pytest.raises(HTTPException) as exc:
            _expiry(**kw)
        assert exc.value.status_code == 422
    _expiry(current_expires_at=_in(-1), clear_expires_at=True)
    _expiry(current_expires_at=_in(-1), expires_at=_in(5))
    _expiry(current_expires_at=_in(-1), status="draft")


def test_archives_only_expired_published_and_unpins(Session):
    expired = _add(Session, status="published", expires_at=_in(-1), is_pinned=True)
    live = _add(Session, status="published", expires_at=_in(24))
    forever = _add(Session, status="published")
    draft = _add(Session, status="draft", expires_at=_in(-1))
    assert archive_module.ArchiveExpiredPosts() == 1
    row = _row(Session, expired)
    assert row.status == "archived" and row.is_pinned is False and row.expires_at is not None
    assert _row(Session, live).status == "published" and _row(Session, forever).status == "published"
    assert _row(Session, draft).status == "draft"
    assert archive_module.ArchiveExpiredPosts() == 0


def test_deleted_expired_post_is_left_alone(Session):
    pid = _add(Session, status="published", expires_at=_in(-1), deleted_at=_in(-2))
    assert archive_module.ArchiveExpiredPosts() == 0
    assert _row(Session, pid).status == "published"


def test_clear_expires_at(Session):
    pid = _add(Session, status="published", expires_at=_in(24))
    changes = modify_module.ModifyPost(ip=IP, post_id=pid, clear_expires_at=True)
    assert changes and _row(Session, pid).expires_at is None


def test_panel_hides_expired_published_even_before_archiving(Session):
    expired = _add(Session, status="published", expires_at=_in(-5))
    live = _add(Session, status="published", expires_at=_in(48))
    own_draft = _add(Session, status="draft")
    for status, expected in ((None, {live, own_draft}), ("published", {live}), ("archived", set())):
        flt = PostServices._build_panel_filters(
            ip=IP, scope="global", requester_group_id=None, user_group=[], user_id=USER, status=status)
        with Session() as s:
            ids = {row.id for row in s.query(post_model.Post).where(flt)}
        assert ids == expected, status
        assert expired not in ids
