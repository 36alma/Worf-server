"""Bejegyzés kitűzése (PinPost) és a panel rendezése."""
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import post_model  # noqa: E402
from fastapi import HTTPException  # noqa: E402

pin_module = importlib.import_module("services.post.utils.modify.pin")
modify_module = importlib.import_module("services.post.utils.modify.post")

IP = "127.0.0.1"


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(pin_module, "SessionLocal", factory)
    monkeypatch.setattr(modify_module, "SessionLocal", factory)
    return factory


def _add(Session, *, is_global=True, group_id=None, status="published"):
    with Session() as s, s.begin():
        p = post_model.Post(
            title="t", content="c", is_global=is_global, group_id=group_id,
            category_id=None, author_id=uuid.uuid4(), status=status)
        s.add(p)
        s.flush()
        return p.id


def _pinned(Session, post_id):
    with Session() as s:
        p = s.get(post_model.Post, post_id)
        return p.is_pinned, p.pinned_at


def test_pin_and_unpin(Session):
    pid = _add(Session)
    assert pin_module.PinPost(ip=IP, post_id=pid, pinned=True) is True
    is_pinned, pinned_at = _pinned(Session, pid)
    assert is_pinned and pinned_at is not None
    assert pin_module.PinPost(ip=IP, post_id=pid, pinned=False) is False
    assert _pinned(Session, pid) == (False, None)


def test_pin_requires_published(Session):
    pid = _add(Session, status="draft")
    with pytest.raises(HTTPException) as exc:
        pin_module.PinPost(ip=IP, post_id=pid, pinned=True)
    assert exc.value.status_code == 422


def test_pin_limit_is_per_scope(Session):
    gid = uuid.uuid4()
    for _ in range(pin_module.MAX_PINNED_PER_SCOPE):
        pin_module.PinPost(ip=IP, post_id=_add(Session), pinned=True)
    with pytest.raises(HTTPException) as exc:
        pin_module.PinPost(ip=IP, post_id=_add(Session), pinned=True)
    assert exc.value.status_code == 422
    # másik scope (csoport) nem érintett
    assert pin_module.PinPost(
        ip=IP, post_id=_add(Session, is_global=False, group_id=gid), pinned=True) is True


def test_pin_unknown_post(Session):
    with pytest.raises(HTTPException) as exc:
        pin_module.PinPost(ip=IP, post_id=uuid.uuid4(), pinned=True)
    assert exc.value.status_code == 404


def test_status_change_unpins(Session):
    pid = _add(Session)
    pin_module.PinPost(ip=IP, post_id=pid, pinned=True)
    changes = modify_module.ModifyPost(ip=IP, post_id=pid, status="archived")
    assert changes and any("kitűzés" in c for c in changes)
    assert _pinned(Session, pid) == (False, None)
