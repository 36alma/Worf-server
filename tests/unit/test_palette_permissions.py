"""`/` parancs-katalógus csoportjogosultság-lekérdezésének unit tesztjei."""
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import (  # noqa: E402
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
)

permissions_module = importlib.import_module("services.palette.permissions")
service_module = importlib.import_module("services.palette.service")

IP = "127.0.0.1"


@pytest.fixture()
def session_factory(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            group_members_models.GroupMembers.__table__,
            group_roles_model.GroupRoles.__table__,
            group_permissions_model.GroupPermissions.__table__,
            group_role_permission_model.GroupRolePermission.__table__,
        ],
    )
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(permissions_module, "SessionLocal", factory)
    yield factory
    engine.dispose()


def _add_role(factory, group_id, permission_names):
    role_id = uuid.uuid4()
    with factory() as session:
        with session.begin():
            session.add(group_roles_model.GroupRoles(id=role_id, group_id=group_id, name="szerep"))
            for name in permission_names:
                permission = group_permissions_model.GroupPermissions(id=uuid.uuid4(), name=name)
                session.add(permission)
                session.flush()
                session.add(group_role_permission_model.GroupRolePermission(
                    id=uuid.uuid4(), group_role_id=role_id, group_permission_id=permission.id))
    return role_id


def _add_member(factory, group_id, user_id, role_id):
    with factory() as session:
        with session.begin():
            session.add(group_members_models.GroupMembers(
                group_id=group_id, user_id=user_id, group_role_id=role_id))


def test_returns_permission_names_of_the_members_role(session_factory):
    group_id, user_id = uuid.uuid4(), uuid.uuid4()
    role_id = _add_role(session_factory, group_id, ["group.task.create", "group.task.read"])
    _add_member(session_factory, group_id, user_id, role_id)

    result = permissions_module.GetMemberGroupPermissionNames(ip=IP, group_id=group_id, user_id=user_id)
    assert result == frozenset({"group.task.create", "group.task.read"})


def test_non_member_gets_none(session_factory):
    assert permissions_module.GetMemberGroupPermissionNames(
        ip=IP, group_id=uuid.uuid4(), user_id=uuid.uuid4()) is None


def test_member_without_role_gets_empty_set(session_factory):
    group_id, user_id = uuid.uuid4(), uuid.uuid4()
    _add_member(session_factory, group_id, user_id, None)

    result = permissions_module.GetMemberGroupPermissionNames(ip=IP, group_id=group_id, user_id=user_id)
    assert result == frozenset()


def test_role_of_another_group_gives_no_permissions(session_factory):
    group_id, other_group_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    foreign_role_id = _add_role(session_factory, other_group_id, ["group.task.delete"])
    _add_member(session_factory, group_id, user_id, foreign_role_id)

    result = permissions_module.GetMemberGroupPermissionNames(ip=IP, group_id=group_id, user_id=user_id)
    assert result == frozenset()


def test_service_filters_catalog_by_member_permissions(session_factory):
    group_id, user_id = uuid.uuid4(), uuid.uuid4()
    role_id = _add_role(session_factory, group_id, ["group.task.create", "group.minutes.read"])
    _add_member(session_factory, group_id, user_id, role_id)

    commands = service_module.list_commands_for_member(ip=IP, group_id=group_id, user_id=user_id)
    by_name = {cmd["name"]: [a["action"] for a in cmd["actions"]] for cmd in commands}
    assert by_name == {"task": ["create"], "minutes": ["reference"]}


def test_service_rejects_non_member_with_403(session_factory):
    with pytest.raises(Exception) as exc_info:
        service_module.list_commands_for_member(
            ip=IP, group_id=uuid.uuid4(), user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 403
