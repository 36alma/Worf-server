"""Task sprint-hozzarendeles (backlog) unit tesztjei a ModifyTask writer-en."""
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
from models import TaskSprintModel, groups_model, task_history_model, task_model  # noqa: E402

modify_task_module = importlib.import_module("services.task.utils.modify.task")

IP = "127.0.0.1"


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            groups_model.Groups.__table__,
            TaskSprintModel.__table__,
            task_model.Task.__table__,
            task_history_model.TaskHistory.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _patch_session(monkeypatch, session_factory):
    monkeypatch.setattr(modify_task_module, "SessionLocal", session_factory)


@pytest.fixture()
def group_id(session_factory):
    new_group_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(groups_model.Groups(
                id=new_group_id, name="Teszt csoport", description="teszt"))
    return new_group_id


@pytest.fixture()
def other_group_id(session_factory):
    new_group_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(groups_model.Groups(
                id=new_group_id, name="Masik csoport", description="teszt"))
    return new_group_id


def _create_sprint(session_factory, group_id, name="Sprint 1") -> uuid.UUID:
    now = datetime.datetime.now(datetime.timezone.utc)
    with session_factory() as session:
        with session.begin():
            sprint = TaskSprintModel(
                group_id=group_id,
                sprint_name=name,
                start_date=now,
                end_date=now + datetime.timedelta(days=14),
            )
            session.add(sprint)
            session.flush()
            return sprint.id


def _create_task(session_factory, group_id, sprint_id=None, parent_task_id=None) -> uuid.UUID:
    with session_factory() as session:
        with session.begin():
            task = task_model.Task(
                issue_key=f"T-{uuid.uuid4().hex[:8].upper()}",
                summary="Teszt task",
                group_id=group_id,
                sprint_id=sprint_id,
                parent_task_id=parent_task_id,
            )
            session.add(task)
            session.flush()
            return task.id


def _get_task(session_factory, task_id) -> task_model.Task:
    with session_factory() as session:
        return session.query(task_model.Task).filter(task_model.Task.id == task_id).one()


def test_modify_task_assigns_sprint_from_same_group(session_factory, group_id):
    sprint_id = _create_sprint(session_factory, group_id)
    task_id = _create_task(session_factory, group_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, sprint_id=sprint_id)

    assert changes == ["sprint_id"]
    task = _get_task(session_factory, task_id)
    assert task.sprint_id == sprint_id

    with session_factory() as session:
        history = session.query(task_history_model.TaskHistory).filter(
            task_history_model.TaskHistory.task_id == task_id).all()
    assert len(history) == 1
    assert history[0].action_type == task_history_model.TaskHistoryActionType.SPRINT_CHANGED
    assert history[0].old_value is None
    assert history[0].new_value == str(sprint_id)


def test_modify_task_rejects_sprint_from_other_group(session_factory, group_id, other_group_id):
    sprint_id = _create_sprint(session_factory, other_group_id)
    task_id = _create_task(session_factory, group_id)

    with pytest.raises(HTTPException) as exc:
        modify_task_module.ModifyTask(ip=IP, task_id=task_id, sprint_id=sprint_id)
    assert exc.value.status_code == 404

    task = _get_task(session_factory, task_id)
    assert task.sprint_id is None


def test_modify_task_unassign_sprint_clears_it(session_factory, group_id):
    sprint_id = _create_sprint(session_factory, group_id)
    task_id = _create_task(session_factory, group_id, sprint_id=sprint_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, unassign_sprint=True)

    assert changes == ["sprint_id"]
    task = _get_task(session_factory, task_id)
    assert task.sprint_id is None

    with session_factory() as session:
        history = session.query(task_history_model.TaskHistory).filter(
            task_history_model.TaskHistory.task_id == task_id).all()
    assert len(history) == 1
    assert history[0].old_value == str(sprint_id)
    assert history[0].new_value is None


def test_modify_task_unassign_sprint_wins_over_sprint_id(session_factory, group_id):
    sprint_id = _create_sprint(session_factory, group_id)
    task_id = _create_task(session_factory, group_id, sprint_id=sprint_id)
    other_sprint_id = _create_sprint(session_factory, group_id, name="Sprint 2")

    changes = modify_task_module.ModifyTask(
        ip=IP, task_id=task_id, sprint_id=other_sprint_id, unassign_sprint=True)

    assert changes == ["sprint_id"]
    task = _get_task(session_factory, task_id)
    assert task.sprint_id is None


def test_modify_task_unassign_sprint_on_backlog_task_is_noop(session_factory, group_id):
    task_id = _create_task(session_factory, group_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, unassign_sprint=True)

    assert changes is None
    task = _get_task(session_factory, task_id)
    assert task.sprint_id is None

    with session_factory() as session:
        history_count = session.query(task_history_model.TaskHistory).filter(
            task_history_model.TaskHistory.task_id == task_id).count()
    assert history_count == 0


def test_modify_task_without_sprint_fields_leaves_sprint_unchanged(session_factory, group_id):
    sprint_id = _create_sprint(session_factory, group_id)
    task_id = _create_task(session_factory, group_id, sprint_id=sprint_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, summary="Uj cim")

    assert changes == ["summary"]
    task = _get_task(session_factory, task_id)
    assert task.sprint_id == sprint_id


def _history(session_factory, task_id) -> list[task_history_model.TaskHistory]:
    with session_factory() as session:
        return session.query(task_history_model.TaskHistory).filter(
            task_history_model.TaskHistory.task_id == task_id).all()


def test_modify_task_sets_parent_from_same_group(session_factory, group_id):
    parent_id = _create_task(session_factory, group_id)
    task_id = _create_task(session_factory, group_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, parent_task_id=parent_id)

    assert changes == ["parent_task_id"]
    assert _get_task(session_factory, task_id).parent_task_id == parent_id
    history = _history(session_factory, task_id)
    assert len(history) == 1
    assert history[0].action_type == task_history_model.TaskHistoryActionType.PARENT_CHANGED
    assert history[0].old_value is None
    assert history[0].new_value == str(parent_id)


def test_modify_task_same_parent_is_noop(session_factory, group_id):
    parent_id = _create_task(session_factory, group_id)
    task_id = _create_task(session_factory, group_id, parent_task_id=parent_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, parent_task_id=parent_id)

    assert changes is None
    assert _history(session_factory, task_id) == []


def test_modify_task_rejects_parent_from_other_group(session_factory, group_id, other_group_id):
    parent_id = _create_task(session_factory, other_group_id)
    task_id = _create_task(session_factory, group_id)

    with pytest.raises(HTTPException) as exc:
        modify_task_module.ModifyTask(ip=IP, task_id=task_id, parent_task_id=parent_id)
    assert exc.value.status_code == 404
    assert _get_task(session_factory, task_id).parent_task_id is None


def test_modify_task_rejects_self_as_parent(session_factory, group_id):
    task_id = _create_task(session_factory, group_id)

    with pytest.raises(HTTPException) as exc:
        modify_task_module.ModifyTask(ip=IP, task_id=task_id, parent_task_id=task_id)
    assert exc.value.status_code == 422
    assert _get_task(session_factory, task_id).parent_task_id is None


def test_modify_task_rejects_parent_cycle(session_factory, group_id):
    root_id = _create_task(session_factory, group_id)
    child_id = _create_task(session_factory, group_id, parent_task_id=root_id)
    grandchild_id = _create_task(session_factory, group_id, parent_task_id=child_id)

    with pytest.raises(HTTPException) as exc:
        modify_task_module.ModifyTask(ip=IP, task_id=root_id, parent_task_id=grandchild_id)
    assert exc.value.status_code == 422
    assert _get_task(session_factory, root_id).parent_task_id is None


def test_modify_task_unassign_parent_clears_it(session_factory, group_id):
    parent_id = _create_task(session_factory, group_id)
    task_id = _create_task(session_factory, group_id, parent_task_id=parent_id)
    other_parent_id = _create_task(session_factory, group_id)

    changes = modify_task_module.ModifyTask(
        ip=IP, task_id=task_id, parent_task_id=other_parent_id, unassign_parent=True)

    assert changes == ["parent_task_id"]
    assert _get_task(session_factory, task_id).parent_task_id is None
    history = _history(session_factory, task_id)
    assert len(history) == 1
    assert history[0].old_value == str(parent_id)
    assert history[0].new_value is None


def test_modify_task_unassign_parent_without_parent_is_noop(session_factory, group_id):
    task_id = _create_task(session_factory, group_id)

    changes = modify_task_module.ModifyTask(ip=IP, task_id=task_id, unassign_parent=True)

    assert changes is None
    assert _history(session_factory, task_id) == []
