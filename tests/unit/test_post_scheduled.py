"""Időzített publikálás: validáció, atomi publikálás, láthatóság."""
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

due_module = importlib.import_module("services.post.utils.modify.publish_due")
modify_module = importlib.import_module("services.post.utils.modify.post")
post_service = importlib.import_module("services.post.post")
PostServices = post_service.PostServices

IP = "127.0.0.1"
USER = uuid.uuid4()
UTC = datetime.timezone.utc


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[post_model.Post.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(due_module, "SessionLocal", factory)
    monkeypatch.setattr(modify_module, "SessionLocal", factory)
    return factory


def _add(Session, **kw):
    with Session() as s, s.begin():
        p = post_model.Post(
            title="t", content="c", is_global=True, category_id=uuid.uuid4(), author_id=USER, **kw)
        s.add(p)
        s.flush()
        return p.id


def _status(Session, pid):
    with Session() as s:
        return s.get(post_model.Post, pid).status


def _in(minutes):
    return datetime.datetime.now(UTC) + datetime.timedelta(minutes=minutes)


def _validate(status, publish_at, current=None):
    PostServices._validate_schedule(ip=IP, status=status, publish_at=publish_at, current_publish_at=current)


def test_schedule_validation():
    _validate("scheduled", _in(10))
    _validate("published", None)
    for status, at in (
        ("scheduled", None),                                   # kötelező
        ("scheduled", _in(-10)),                               # múltbeli
        ("scheduled", datetime.datetime(2099, 1, 1)),          # időzóna nélkül
        ("published", _in(10)),                                # más állapothoz tilos
    ):
        with pytest.raises(HTTPException) as exc:
            _validate(status, at)
        assert exc.value.status_code == 422
    _validate("scheduled", None, current=_in(10))  # már időzített poszt új időpont nélkül


def test_publishes_only_due_scheduled_posts(Session):
    due = _add(Session, status="scheduled", publish_at=_in(-1))
    later = _add(Session, status="scheduled", publish_at=_in(60 * 24))
    draft = _add(Session, status="draft", publish_at=None)
    published = due_module.PublishDuePosts()
    assert [p.id for p in published] == [due]
    assert _status(Session, due) == "published"
    assert _status(Session, later) == "scheduled" and _status(Session, draft) == "draft"
    assert due_module.PublishDuePosts() == []  # idempotens, nem publikál kétszer


def test_deleted_scheduled_post_is_not_published(Session):
    pid = _add(Session, status="scheduled", publish_at=_in(-1), deleted_at=_in(-5))
    assert due_module.PublishDuePosts() == []
    assert _status(Session, pid) == "scheduled"


def test_leaving_scheduled_clears_publish_at(Session):
    pid = _add(Session, status="scheduled", publish_at=_in(30))
    modify_module.ModifyPost(ip=IP, post_id=pid, status="draft")
    with Session() as s:
        assert s.get(post_model.Post, pid).publish_at is None


def test_publish_due_posts_sends_notification(Session, monkeypatch):
    sent = []
    monkeypatch.setattr(
        PostServices, "_PostServices__send_post_created_notification",
        staticmethod(lambda **kw: sent.append(kw)))
    pid = _add(Session, status="scheduled", publish_at=_in(-1))
    assert PostServices.publish_due_posts() == 1
    assert len(sent) == 1 and sent[0]["post_id"] == pid and sent[0]["user_id"] == USER
