"""Csoporttag-keresés unit tesztjei (`@mention` autocomplete, 7. fázis)."""
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import group_members_models, user_model  # noqa: E402

search_users_module = importlib.import_module("services.minutes.utils.get.search_users")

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
        tables=[user_model.User.__table__, group_members_models.GroupMembers.__table__],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


def _add_user(session_factory, username, full_name):
    user_id = uuid.uuid4()
    with session_factory() as session:
        with session.begin():
            session.add(user_model.User(
                id=user_id, username=username, email=f"{username}@example.com",
                full_name=full_name, password="x", is_active=True,
            ))
    return user_id


def _add_membership(session_factory, group_id, user_id):
    with session_factory() as session:
        with session.begin():
            session.add(group_members_models.GroupMembers(group_id=group_id, user_id=user_id))


def test_search_finds_member_by_full_name(monkeypatch, session_factory):
    monkeypatch.setattr(search_users_module, "SessionLocal", session_factory)
    group_id = uuid.uuid4()
    user_id = _add_user(session_factory, "teszt.elek", "Teszt Elek")
    _add_membership(session_factory, group_id, user_id)

    results = search_users_module.SearchGroupUsers(ip=IP, group_id=group_id, query="Elek")
    assert results == [(user_id, "teszt.elek", "Teszt Elek")]


def test_search_excludes_other_group_members(monkeypatch, session_factory):
    monkeypatch.setattr(search_users_module, "SessionLocal", session_factory)
    group_id = uuid.uuid4()
    other_group_id = uuid.uuid4()
    user_id = _add_user(session_factory, "kulso.user", "Külső Felhasználó")
    _add_membership(session_factory, other_group_id, user_id)

    results = search_users_module.SearchGroupUsers(ip=IP, group_id=group_id, query="Külső")
    assert results == []


def test_search_blank_query_returns_empty(monkeypatch, session_factory):
    monkeypatch.setattr(search_users_module, "SessionLocal", session_factory)
    results = search_users_module.SearchGroupUsers(ip=IP, group_id=uuid.uuid4(), query="   ")
    assert results == []


def test_search_respects_limit(monkeypatch, session_factory):
    monkeypatch.setattr(search_users_module, "SessionLocal", session_factory)
    group_id = uuid.uuid4()
    for i in range(5):
        user_id = _add_user(session_factory, f"tag{i}", f"Tag Felhasználó {i}")
        _add_membership(session_factory, group_id, user_id)

    results = search_users_module.SearchGroupUsers(ip=IP, group_id=group_id, query="Tag", limit=2)
    assert len(results) == 2
