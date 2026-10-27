"""Bejegyzés soft delete, visszaállítás, végleges törlés és lejárt kuka takarítás."""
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

delete_module = importlib.import_module("services.post.utils.delete.post")
restore_module = importlib.import_module("services.post.utils.delete.restore")
purge_module = importlib.import_module("services.post.utils.delete.purge")
all_module = importlib.import_module("services.post.utils.get.all")
pin_module = importlib.import_module("services.post.utils.modify.pin")

IP = "127.0.0.1"
USER = uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    for module in (delete_module, restore_module, purge_module, all_module, pin_module):
        monkeypatch.setattr(module, "SessionLocal", factory)
    return factory


def _add(Session, **kw):
    with Session() as s, s.begin():
        p = post_model.Post(
            title="t", content="c", is_global=True, category_id=None, author_id=USER, **kw)
        s.add(p)
        s.flush()
        return p.id


def _row(Session, post_id):
    with Session() as s:
        return s.get(post_model.Post, post_id)


def test_delete_is_soft_and_unpins(Session):
    pid = _add(Session, is_pinned=True)
    assert delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid) is True
    row = _row(Session, pid)
    assert row is not None and row.deleted_at is not None and row.deleted_by == USER
    assert row.is_pinned is False and row.pinned_at is None


def test_deleted_post_is_hidden_from_get_but_not_with_flag(Session):
    pid = _add(Session)
    delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    with pytest.raises(HTTPException) as exc:
        all_module.GetAllParameter(ip=IP, post_id=pid)
    assert exc.value.status_code == 404
    assert all_module.GetAllParameter(ip=IP, post_id=pid, include_deleted=True).deleted_by == USER


def test_double_delete_is_not_found(Session):
    pid = _add(Session)
    delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    with pytest.raises(HTTPException) as exc:
        delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    assert exc.value.status_code == 404


def test_restore(Session):
    pid = _add(Session)
    delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    assert restore_module.RestorePost(ip=IP, user_id=USER, post_id=pid) is True
    row = _row(Session, pid)
    assert row.deleted_at is None and row.deleted_by is None
    with pytest.raises(HTTPException) as exc:  # már nincs a kukában
        restore_module.RestorePost(ip=IP, user_id=USER, post_id=pid)
    assert exc.value.status_code == 404


def test_purge_only_from_trash(Session):
    pid = _add(Session)
    with pytest.raises(HTTPException) as exc:
        purge_module.PurgePost(ip=IP, user_id=USER, post_id=pid)
    assert exc.value.status_code == 404
    delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    assert purge_module.PurgePost(ip=IP, user_id=USER, post_id=pid) is True
    assert _row(Session, pid) is None


def test_pin_rejects_deleted_post(Session):
    pid = _add(Session, status="published")
    delete_module.DeletePost(ip=IP, user_id=USER, post_id=pid)
    with pytest.raises(HTTPException) as exc:
        pin_module.PinPost(ip=IP, post_id=pid, pinned=True)
    assert exc.value.status_code == 404


def test_purge_expired(Session):
    now = datetime.datetime.now(datetime.timezone.utc)
    old = _add(Session, deleted_at=now - datetime.timedelta(days=40))
    fresh = _add(Session, deleted_at=now - datetime.timedelta(days=2))
    live = _add(Session)
    assert purge_module.PurgeExpiredPosts(retention_days=30) == 1
    assert _row(Session, old) is None
    assert _row(Session, fresh) is not None and _row(Session, live) is not None
