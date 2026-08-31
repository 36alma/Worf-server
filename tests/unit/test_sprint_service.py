"""Sprint domain szolgaltatas es a sprint route helperek unit tesztjei."""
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
from models import TaskSprintModel, groups_model  # noqa: E402

sprint_module = importlib.import_module("services.task.sprint")
sprint_route = importlib.import_module("api.v1.sprint_route")

IP = "127.0.0.1"


class _AlwaysExistingGroup:
    """A Group szolgaltatas helyettesitese: minden csoportot letezonek tekint."""

    def isExists(self, group_id: uuid.UUID) -> bool:
        return True


class _NeverExistingGroup:
    """A Group szolgaltatas helyettesitese: egyetlen csoportot sem talal."""

    def isExists(self, group_id: uuid.UUID) -> bool:
        return False


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine, tables=[groups_model.Groups.__table__, TaskSprintModel.__table__])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def group_id(session_factory):
    new_group_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(groups_model.Groups(
                id=new_group_id, name="Teszt csoport", description="teszt"))
    return new_group_id


@pytest.fixture()
def service(monkeypatch, session_factory):
    monkeypatch.setattr(sprint_module, "SessionLocal", session_factory)
    monkeypatch.setattr(sprint_module, "Group", _AlwaysExistingGroup)
    return sprint_module.Sprint()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create(service, group_id, name="Sprint 1", days_from_now=0, length_days=14):
    start = _now() + datetime.timedelta(days=days_from_now)
    return service.CreateSprint(
        ip=IP,
        group_id=group_id,
        sprint_name=name,
        start_date=start,
        end_date=start + datetime.timedelta(days=length_days),
        sprint_goal="cel",
    )


def test_create_sprint_returns_id_and_fills_created_at(service, group_id):
    sprint_id = _create(service, group_id)

    assert isinstance(sprint_id, uuid.UUID)

    sprint = service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=group_id)
    assert sprint.sprint_name == "Sprint 1"
    assert sprint.group_id == group_id
    assert sprint.created_at is not None
    assert sprint.modified_at is None


def test_create_sprint_rejects_inverted_date_range(service, group_id):
    start = _now()
    with pytest.raises(HTTPException) as exc:
        service.CreateSprint(
            ip=IP,
            group_id=group_id,
            sprint_name="Rossz",
            start_date=start,
            end_date=start - datetime.timedelta(days=1),
        )
    assert exc.value.status_code == 422


def test_create_sprint_rejects_missing_group(monkeypatch, session_factory):
    monkeypatch.setattr(sprint_module, "SessionLocal", session_factory)
    monkeypatch.setattr(sprint_module, "Group", _NeverExistingGroup)
    service = sprint_module.Sprint()

    with pytest.raises(HTTPException) as exc:
        _create(service, uuid.uuid4())
    assert exc.value.status_code == 404


def test_get_sprint_is_group_scoped(service, group_id):
    sprint_id = _create(service, group_id)

    with pytest.raises(HTTPException) as exc:
        service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=uuid.uuid4())
    assert exc.value.status_code == 404


def test_modify_sprint_sets_modified_at_and_reports_changes(service, group_id):
    sprint_id = _create(service, group_id)

    changes = service.ModifySprint(
        ip=IP, sprint_id=sprint_id, group_id=group_id,
        sprint_name="Sprint 2", sprint_goal="uj cel")

    assert changes == ["sprint_name", "sprint_goal"]

    sprint = service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=group_id)
    assert sprint.sprint_name == "Sprint 2"
    assert sprint.sprint_goal == "uj cel"
    assert sprint.modified_at is not None


def test_modify_sprint_without_fields_keeps_modified_at_empty(service, group_id):
    sprint_id = _create(service, group_id)

    assert service.ModifySprint(ip=IP, sprint_id=sprint_id, group_id=group_id) == []

    sprint = service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=group_id)
    assert sprint.modified_at is None


def test_modify_sprint_validates_new_start_against_stored_end(service, group_id):
    sprint_id = _create(service, group_id, length_days=7)

    with pytest.raises(HTTPException) as exc:
        service.ModifySprint(
            ip=IP, sprint_id=sprint_id, group_id=group_id,
            start_date=_now() + datetime.timedelta(days=30))
    assert exc.value.status_code == 422


def test_modify_sprint_is_group_scoped(service, group_id):
    sprint_id = _create(service, group_id)

    with pytest.raises(HTTPException) as exc:
        service.ModifySprint(
            ip=IP, sprint_id=sprint_id, group_id=uuid.uuid4(), sprint_name="X")
    assert exc.value.status_code == 404


def test_delete_sprint_removes_the_record(service, group_id):
    sprint_id = _create(service, group_id)

    assert service.DeleteSprint(ip=IP, sprint_id=sprint_id, group_id=group_id) is True

    with pytest.raises(HTTPException) as exc:
        service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=group_id)
    assert exc.value.status_code == 404


def test_delete_sprint_is_group_scoped(service, group_id):
    sprint_id = _create(service, group_id)

    with pytest.raises(HTTPException) as exc:
        service.DeleteSprint(ip=IP, sprint_id=sprint_id, group_id=uuid.uuid4())
    assert exc.value.status_code == 404

    assert service.GetSprint(ip=IP, sprint_id=sprint_id, group_id=group_id) is not None


def test_list_sprints_orders_by_start_date_desc(service, group_id):
    _create(service, group_id, name="Regi", days_from_now=-30)
    _create(service, group_id, name="Uj", days_from_now=30)

    sprints = service.ListSprints(ip=IP, group_id=group_id)

    assert [sprint.sprint_name for sprint in sprints] == ["Uj", "Regi"]


def test_list_sprints_respects_limit(service, group_id):
    for index in range(3):
        _create(service, group_id, name=f"Sprint {index}", days_from_now=index * 20)

    assert len(service.ListSprints(ip=IP, group_id=group_id, limit=2)) == 2


def test_list_sprints_is_group_scoped(service, group_id):
    _create(service, group_id)

    assert service.ListSprints(ip=IP, group_id=uuid.uuid4()) == []


def test_to_sprint_uuid_rejects_invalid_value():
    api = sprint_route.Sprint_API()

    with pytest.raises(HTTPException) as exc:
        api._to_sprint_uuid(ip=IP, raw_value="nem-uuid")
    assert exc.value.status_code == 422


def test_to_sprint_uuid_rejects_missing_value():
    api = sprint_route.Sprint_API()

    with pytest.raises(HTTPException) as exc:
        api._to_sprint_uuid(ip=IP, raw_value=None)
    assert exc.value.status_code == 422


def test_to_sprint_uuid_accepts_plain_uuid():
    api = sprint_route.Sprint_API()
    expected = uuid.uuid4()

    assert api._to_sprint_uuid(ip=IP, raw_value=str(expected)) == expected


def test_to_group_uuid_falls_back_to_plain_uuid(monkeypatch):
    expected = uuid.uuid4()

    class _FailingGroupID:
        def decode(self, raw_value: str) -> uuid.UUID:
            raise ValueError("not encrypted")

    monkeypatch.setattr(sprint_route, "GroupID", _FailingGroupID)

    assert sprint_route.Sprint_API._to_group_uuid(ip=IP, raw_value=str(expected)) == expected


def test_to_group_uuid_rejects_missing_value():
    with pytest.raises(HTTPException) as exc:
        sprint_route.Sprint_API._to_group_uuid(ip=IP, raw_value=None)
    assert exc.value.status_code == 422


def test_modify_sprint_accepts_naive_datetime(service, group_id):
    """Idozona nelkuli input sem okozhat TypeError-t a tz-aware oszlopok mellett."""
    sprint_id = _create(service, group_id, length_days=30)
    naive_start = (_now() + datetime.timedelta(days=1)).replace(tzinfo=None)

    changes = service.ModifySprint(
        ip=IP, sprint_id=sprint_id, group_id=group_id, start_date=naive_start)

    assert changes == ["start_date"]


def test_validate_date_range_handles_mixed_awareness():
    naive_start = datetime.datetime(2026, 1, 10, 12, 0)
    aware_end = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)

    with pytest.raises(HTTPException) as exc:
        sprint_module.Sprint._validate_date_range(
            ip=IP, start_date=naive_start, end_date=aware_end)
    assert exc.value.status_code == 422


def test_validate_date_range_accepts_ordered_mixed_awareness():
    naive_start = datetime.datetime(2026, 1, 1, 12, 0)
    aware_end = datetime.datetime(2026, 1, 10, 12, 0, tzinfo=datetime.timezone.utc)

    assert sprint_module.Sprint._validate_date_range(
        ip=IP, start_date=naive_start, end_date=aware_end) is None
