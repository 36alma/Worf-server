"""Kapcsolt entitások: csoport-hatókör, 404-egységesítés, csere, megszűnt entitások kihagyása."""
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
from models.files.files import Files  # noqa: E402
from models.minutes.meeting_minutes_model import MeetingMinutes  # noqa: E402
from models.post.post_link import PostLink  # noqa: E402
from models.task.task_model import Task  # noqa: E402
from models.task.task_sprint import TaskSprintModel  # noqa: E402

link = importlib.import_module("services.post.utils.link")

IP = "127.0.0.1"
USER = uuid.uuid4()
GROUP, OTHER_GROUP = uuid.uuid4(), uuid.uuid4()
NOW = datetime.datetime.now(datetime.timezone.utc)


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        t.__table__ for t in (post_model.Post, PostLink, Task, TaskSprintModel, MeetingMinutes, Files)])  # type: ignore[attr-defined,misc]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(link, "SessionLocal", factory)
    return factory


def _add(Session, obj):
    with Session() as s, s.begin():
        s.add(obj)
        s.flush()
        return obj.id


def _task(Session, group=GROUP):
    return _add(Session, Task(issue_key=f"K-{uuid.uuid4().hex[:6]}", summary="Feladat", group_id=group))


def _sprint(Session, group=GROUP):
    return _add(Session, TaskSprintModel(group_id=group, sprint_name="Sprint 1", start_date=NOW, end_date=NOW))


def _minutes(Session, group=GROUP, deleted=False):
    return _add(Session, MeetingMinutes(
        group_id=group, subject="Ülés", meeting_date=NOW, deleted_at=NOW if deleted else None))


def _file(Session, group=GROUP, scope="group", deleted=False):
    return _add(Session, Files(
        original_name="terv.pdf", owner_id=USER, scope=scope, group_id=group, deleted_at=NOW if deleted else None))


def _post(Session):
    return _add(Session, post_model.Post(
        title="t", content="c", is_global=False, group_id=GROUP, category_id=None, author_id=USER))


def _code(**kw):
    with pytest.raises(HTTPException) as exc:
        link.ResolvePostLinks(**kw)
    return exc.value.status_code


def test_resolves_same_group_entities(Session):
    links = [("task", _task(Session)), ("sprint", _sprint(Session)),
             ("minutes", _minutes(Session)), ("file", _file(Session))]
    assert link.ResolvePostLinks(ip=IP, links=links + links[:1], is_global=False, group_id=GROUP) == links


def test_rejects_other_group_missing_deleted_and_private(Session):
    for bad in (("task", _task(Session, OTHER_GROUP)), ("sprint", _sprint(Session, OTHER_GROUP)),
                ("minutes", _minutes(Session, OTHER_GROUP)), ("minutes", _minutes(Session, deleted=True)),
                ("file", _file(Session, OTHER_GROUP)), ("file", _file(Session, deleted=True)),
                ("file", _file(Session, group=None, scope="private")), ("task", uuid.uuid4())):
        assert _code(ip=IP, links=[bad], is_global=False, group_id=GROUP) == 404, bad


def test_global_post_cannot_have_links_and_limit(Session):
    assert _code(ip=IP, links=[("task", _task(Session))], is_global=True, group_id=None) == 422
    assert link.ResolvePostLinks(ip=IP, links=[], is_global=True, group_id=None) == []
    many = [("task", _task(Session)) for _ in range(11)]
    assert _code(ip=IP, links=many, is_global=False, group_id=GROUP) == 422


def test_set_replaces_and_get_labels(Session):
    pid, t, s = _post(Session), _task(Session), _sprint(Session)
    assert link.SetPostLinks(ip=IP, post_id=pid, links=[("task", t), ("sprint", s)], created_by=USER) is True
    assert link.SetPostLinks(ip=IP, post_id=pid, links=[("sprint", s), ("task", t)], created_by=USER) is False
    labels = {(i.entity_type, i.entity_id): i.label for i in link.GetPostLinks(ip=IP, post_id=pid, group_id=GROUP)}
    assert labels[("sprint", s)] == "Sprint 1" and labels[("task", t)].endswith(": Feladat")
    assert link.SetPostLinks(ip=IP, post_id=pid, links=[("sprint", s)], created_by=USER) is True
    assert [i.entity_type for i in link.GetPostLinks(ip=IP, post_id=pid, group_id=GROUP)] == ["sprint"]
    assert link.SetPostLinks(ip=IP, post_id=pid, links=[], created_by=USER) is True
    assert link.GetPostLinks(ip=IP, post_id=pid, group_id=GROUP) == []


def test_vanished_entities_are_omitted_on_read(Session):
    pid, m = _post(Session), _minutes(Session)
    link.SetPostLinks(ip=IP, post_id=pid, links=[("minutes", m)], created_by=USER)
    with Session() as s, s.begin():
        s.get(MeetingMinutes, m).deleted_at = NOW
    assert link.GetPostLinks(ip=IP, post_id=pid, group_id=GROUP) == []


def test_entity_id_roundtrip():
    for entity_type in ("task", "minutes", "file", "sprint"):
        entity_id = uuid.uuid4()
        assert link.decode_entity_id(IP, entity_type, link.encode_entity_id(entity_type, entity_id)) == entity_id
    with pytest.raises(HTTPException):
        link.decode_entity_id(IP, "sprint", "nem-uuid")
    with pytest.raises(HTTPException):
        link.decode_entity_id(IP, "unknown", "x")
