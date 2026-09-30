"""Jegyzőkönyvvezető/hitelesítő alkalmassági szabályok (services.minutes.utils.eligibility) tesztjei."""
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
    user_model,
)

eligibility = importlib.import_module("services.minutes.utils.eligibility")

IP = "127.0.0.1"
READ = "group.minutes.read"
APPROVE = "group.minutes.approve"
MODIFY = "group.minutes.modify"


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine,
        tables=[
            user_model.User.__table__,
            group_members_models.GroupMembers.__table__,
            group_permissions_model.GroupPermissions.__table__,
            group_role_permission_model.GroupRolePermission.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _patched_session(monkeypatch, session_factory):
    monkeypatch.setattr(eligibility, "SessionLocal", session_factory)


def _seed(session_factory):
    """Egy csoport, három szerepkör (permission-készlet), tagok szerepkörönként."""
    group_id = uuid.uuid4()
    with session_factory() as session:
        permissions = {}
        for name in (READ, APPROVE, MODIFY):
            row = group_permissions_model.GroupPermissions(name=name)
            session.add(row)
            session.flush()
            permissions[name] = row.id
        roles = {
            "full": [READ, APPROVE, MODIFY],
            "reader": [READ],
            "witness": [READ, APPROVE],
            "editor": [MODIFY],
            "none": [],
        }
        role_ids = {}
        for role_name, permission_names in roles.items():
            role_id = uuid.uuid4()
            role_ids[role_name] = role_id
            for permission_name in permission_names:
                session.add(group_role_permission_model.GroupRolePermission(
                    group_role_id=role_id, group_permission_id=permissions[permission_name]))
        users = {}
        for role_name, role_id in role_ids.items():
            user = user_model.User(
                username=f"{role_name}_user", full_name=f"{role_name.title()} Felhasználó",
                email=f"{role_name}@example.com", password="x")
            session.add(user)
            session.flush()
            users[role_name] = user.id
            session.add(group_members_models.GroupMembers(
                group_id=group_id, user_id=user.id, group_role_id=role_id))
        session.commit()
    return group_id, users


def _has(group_id, user_id, *permissions):
    return eligibility.UserHasGroupPermissions(
        ip=IP, group_id=group_id, user_id=user_id, permissions=permissions)


def test_permission_check_requires_every_permission(session_factory):
    group_id, users = _seed(session_factory)

    assert _has(group_id, users["witness"], READ, APPROVE) is True
    assert _has(group_id, users["full"], READ, APPROVE) is True
    assert _has(group_id, users["reader"], READ, APPROVE) is False
    assert _has(group_id, users["none"], READ) is False


def test_permission_check_rejects_non_member_and_inactive_user(session_factory):
    group_id, users = _seed(session_factory)

    assert _has(group_id, uuid.uuid4(), READ) is False
    assert _has(uuid.uuid4(), users["full"], READ) is False

    with session_factory() as session:
        session.get(user_model.User, users["full"]).is_active = False
        session.commit()
    assert _has(group_id, users["full"], READ) is False


def test_witness_candidates_need_read_and_approve(session_factory):
    group_id, users = _seed(session_factory)

    candidates = eligibility.ListWitnessCandidates(ip=IP, group_id=group_id)

    assert {c[0] for c in candidates} == {users["full"], users["witness"]}


def test_witness_candidates_filter_exclude_and_limit(session_factory):
    group_id, users = _seed(session_factory)

    by_query = eligibility.ListWitnessCandidates(ip=IP, group_id=group_id, query="witness")
    assert [c[0] for c in by_query] == [users["witness"]]

    without_taker = eligibility.ListWitnessCandidates(
        ip=IP, group_id=group_id, exclude_user_id=users["full"])
    assert [c[0] for c in without_taker] == [users["witness"]]

    assert len(eligibility.ListWitnessCandidates(ip=IP, group_id=group_id, limit=1)) == 1
    assert eligibility.ListWitnessCandidates(ip=IP, group_id=uuid.uuid4()) == []


def test_witness_candidates_skip_inactive_users(session_factory):
    group_id, users = _seed(session_factory)
    with session_factory() as session:
        session.get(user_model.User, users["witness"]).is_active = False
        session.commit()

    assert [c[0] for c in eligibility.ListWitnessCandidates(ip=IP, group_id=group_id)] == [users["full"]]


def _code(exc_info):
    return exc_info.value.detail


def test_minute_taker_rules(session_factory):
    group_id, users = _seed(session_factory)

    eligibility.EnsureMinuteTakerEligible(ip=IP, group_id=group_id, user_id=users["editor"])

    with pytest.raises(Exception) as missing:
        eligibility.EnsureMinuteTakerEligible(ip=IP, group_id=group_id, user_id=None)
    assert (missing.value.status_code, _code(missing)) == (422, "minutes.minute_taker_required")

    with pytest.raises(Exception) as ineligible:
        eligibility.EnsureMinuteTakerEligible(ip=IP, group_id=group_id, user_id=users["witness"])
    assert (ineligible.value.status_code, _code(ineligible)) == (422, "minutes.minute_taker_not_eligible")


def test_witness_rules(session_factory):
    group_id, users = _seed(session_factory)
    taker = users["full"]

    eligibility.EnsureWitnessEligible(
        ip=IP, group_id=group_id, user_id=users["witness"], minute_taker_id=taker)

    cases = [
        (None, "minutes.witness_requires_registered_user"),
        (taker, "minutes.witness_is_minute_taker"),
        (users["reader"], "minutes.witness_not_eligible"),
        (uuid.uuid4(), "minutes.witness_not_eligible"),
    ]
    for user_id, expected_code in cases:
        with pytest.raises(Exception) as exc_info:
            eligibility.EnsureWitnessEligible(
                ip=IP, group_id=group_id, user_id=user_id, minute_taker_id=taker)
        assert (exc_info.value.status_code, _code(exc_info)) == (422, expected_code)


def test_eligible_user_ids_is_a_batch_filter(session_factory):
    group_id, users = _seed(session_factory)
    asked = [users[name] for name in ("full", "witness", "reader", "none")] + [uuid.uuid4()]

    result = eligibility.EligibleUserIds(ip=IP, group_id=group_id, user_ids=asked, permissions=(READ, APPROVE))

    assert result == {users["full"], users["witness"]}
    assert eligibility.EligibleUserIds(ip=IP, group_id=group_id, user_ids=[], permissions=(READ,)) == set()
    assert eligibility.EligibleUserIds(
        ip=IP, group_id=uuid.uuid4(), user_ids=asked, permissions=(READ, APPROVE)) == set()


def test_eligible_user_ids_skips_inactive_users(session_factory):
    group_id, users = _seed(session_factory)
    with session_factory() as session:
        session.get(user_model.User, users["witness"]).is_active = False
        session.commit()

    result = eligibility.EligibleUserIds(
        ip=IP, group_id=group_id, user_ids=[users["witness"], users["full"]], permissions=(READ, APPROVE))

    assert result == {users["full"]}


def test_minute_taker_candidates_need_modify_and_support_exclusion(session_factory):
    group_id, users = _seed(session_factory)

    everyone = eligibility.ListMinuteTakerCandidates(ip=IP, group_id=group_id)
    assert {c[0] for c in everyone} == {users["full"], users["editor"]}

    without = eligibility.ListMinuteTakerCandidates(
        ip=IP, group_id=group_id, exclude_user_ids=[users["full"]])
    assert [c[0] for c in without] == [users["editor"]]

    by_query = eligibility.ListMinuteTakerCandidates(ip=IP, group_id=group_id, query="editor")
    assert [c[0] for c in by_query] == [users["editor"]]
