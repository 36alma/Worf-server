"""GetTaskPanel backlog/sprint szuro unit tesztjei."""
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
from models import SprintStatus, TaskSprintModel, groups_model, task_history_model, task_model  # noqa: E402

task_service_module = importlib.import_module("services.task.task")
get_all_module = importlib.import_module("services.task.utils.get.all")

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
    monkeypatch.setattr(task_service_module, "SessionLocal", session_factory)
    monkeypatch.setattr(get_all_module, "SessionLocal", session_factory)


@pytest.fixture()
def group_id(session_factory):
    new_group_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(groups_model.Groups(
                id=new_group_id, name="Teszt csoport", description="teszt"))
    return new_group_id


def _create_sprint(session_factory, group_id, name="Sprint 1", status=SprintStatus.PLANNED) -> uuid.UUID:
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc)
    with session_factory() as session:
        with session.begin():
            sprint = TaskSprintModel(
                group_id=group_id,
                sprint_name=name,
                start_date=now,
                end_date=now + datetime.timedelta(days=14),
                status=status,
            )
            session.add(sprint)
            session.flush()
            return sprint.id


def _create_task(
    session_factory, group_id, sprint_id=None,
    status=task_model.TaskStatus.TODO, is_archived=False,
) -> uuid.UUID:
    with session_factory() as session:
        with session.begin():
            task = task_model.Task(
                issue_key=f"T-{uuid.uuid4().hex[:8].upper()}",
                summary="Teszt task",
                group_id=group_id,
                sprint_id=sprint_id,
                status=status,
                is_archived=is_archived,
            )
            session.add(task)
            session.flush()
            return task.id


def test_get_task_panel_backlog_only_returns_unassigned_and_planned_sprint_tasks(session_factory, group_id):
    """Nem indult (PLANNED) sprinthez kotott task is a backlogban latszik."""
    planned_sprint_id = _create_sprint(session_factory, group_id, status=SprintStatus.PLANNED)
    _create_task(session_factory, group_id, sprint_id=planned_sprint_id)
    _create_task(session_factory, group_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, backlog_only=True)

    assert panel["total_tasks"] == 2


def test_get_task_panel_backlog_only_also_includes_active_sprint_tasks(session_factory, group_id):
    """Aktiv sprinthez kotott task is szerepel a backlog nezetben (mindket helyen latszik)."""
    active_sprint_id = _create_sprint(session_factory, group_id, status=SprintStatus.ACTIVE)
    _create_task(session_factory, group_id, sprint_id=active_sprint_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, backlog_only=True)

    assert panel["total_tasks"] == 1
    assert panel["tasks"][0]["location"] == "BOTH"


def test_get_task_panel_backlog_only_excludes_closed_sprint_tasks(session_factory, group_id):
    """Lezart sprinthez kotott (mar csak DONE lehet) task nem latszik a backlogban."""
    closed_sprint_id = _create_sprint(session_factory, group_id, status=SprintStatus.CLOSED)
    _create_task(
        session_factory, group_id, sprint_id=closed_sprint_id,
        status=task_model.TaskStatus.DONE)
    _create_task(session_factory, group_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, backlog_only=True)

    assert panel["total_tasks"] == 1


def test_get_task_panel_location_for_planned_sprint_is_backlog(session_factory, group_id):
    planned_sprint_id = _create_sprint(session_factory, group_id, status=SprintStatus.PLANNED)
    _create_task(session_factory, group_id, sprint_id=planned_sprint_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, sprint_id=planned_sprint_id)

    assert panel["tasks"][0]["location"] == "BACKLOG"


def test_get_task_panel_location_without_sprint_is_backlog(session_factory, group_id):
    _create_task(session_factory, group_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, backlog_only=True)

    assert panel["tasks"][0]["location"] == "BACKLOG"


def test_get_task_panel_sprint_id_filters_to_that_sprint(session_factory, group_id):
    sprint_id = _create_sprint(session_factory, group_id)
    other_sprint_id = _create_sprint(session_factory, group_id, name="Sprint 2")
    _create_task(session_factory, group_id, sprint_id=sprint_id)
    _create_task(session_factory, group_id, sprint_id=other_sprint_id)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, sprint_id=sprint_id)

    assert panel["total_tasks"] == 1


def test_get_task_panel_rejects_sprint_id_and_backlog_only_together(session_factory, group_id):
    _create_task(session_factory, group_id)

    with pytest.raises(HTTPException) as exc:
        task_service_module.TaskServices.get_task_panel(
            ip=IP, user_id=uuid.uuid4(), group_id=group_id,
            page_number=1, load_task_number=50,
            sprint_id=uuid.uuid4(), backlog_only=True)
    assert exc.value.status_code == 422


def test_get_task_panel_excludes_archived_tasks_by_default(session_factory, group_id):
    _create_task(session_factory, group_id, is_archived=True)
    _create_task(session_factory, group_id, is_archived=False)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50)

    assert panel["total_tasks"] == 1
    assert panel["tasks"][0]["is_archived"] is False


def test_get_task_panel_include_archived_returns_archived_tasks_too(session_factory, group_id):
    _create_task(session_factory, group_id, is_archived=True)
    _create_task(session_factory, group_id, is_archived=False)

    panel = task_service_module.TaskServices.get_task_panel(
        ip=IP, user_id=uuid.uuid4(), group_id=group_id,
        page_number=1, load_task_number=50, include_archived=True)

    assert panel["total_tasks"] == 2
