"""Csoportfüggetlen "Teendőim": a hívóra váró szavazások minden csoportban, jogosultság-szűréssel."""
import datetime
import importlib
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    meeting_minutes_model,
    meeting_participant_model,
    user_model,
)

pending_module = importlib.import_module("services.minutes.utils.get.pending_witness")

IP = "127.0.0.1"
READ = "group.minutes.read"
APPROVE = "group.minutes.approve"
Status = meeting_minutes_model.MeetingMinutesStatus
Approval = meeting_participant_model.MeetingParticipantApprovalStatus
Role = meeting_participant_model.MeetingParticipantRole


@pytest.fixture()
def session_factory(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine,
        tables=[
            user_model.User.__table__,
            group_members_models.GroupMembers.__table__,
            group_permissions_model.GroupPermissions.__table__,
            group_role_permission_model.GroupRolePermission.__table__,
            meeting_minutes_model.MeetingMinutes.__table__,
            MeetingMinutesTag.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
        ],
    )
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(pending_module, "SessionLocal", factory)
    yield factory
    engine.dispose()


class _World:
    """Egy felhasználó (`me`) és három csoport eltérő jogokkal + egy másik felhasználó."""

    def __init__(self, session_factory):
        self.factory = session_factory
        self.me = self._user("me")
        self.other = self._user("other")
        self.permission_ids = {}
        with session_factory() as session:
            for name in (READ, APPROVE):
                row = group_permissions_model.GroupPermissions(name=name)
                session.add(row)
                session.flush()
                self.permission_ids[name] = row.id
            session.commit()
        self.full_group = self._group_for_me([READ, APPROVE])
        self.reader_group = self._group_for_me([READ])
        self.approver_group = self._group_for_me([APPROVE])
        self.foreign_group = uuid.uuid4()  # `me` nem tagja

    def _user(self, name):
        with self.factory() as session:
            user = user_model.User(username=name, email=f"{name}@example.com", password="x")
            session.add(user)
            session.commit()
            return user.id

    def _group_for_me(self, permissions):
        group_id, role_id = uuid.uuid4(), uuid.uuid4()
        with self.factory() as session:
            for name in permissions:
                session.add(group_role_permission_model.GroupRolePermission(
                    group_role_id=role_id, group_permission_id=self.permission_ids[name]))
            session.add(group_members_models.GroupMembers(group_id=group_id, user_id=self.me, group_role_id=role_id))
            session.commit()
        return group_id

    def minutes(self, group_id, witness=None, status=Status.PENDING_APPROVAL, approval=Approval.PENDING,
                subject="Jegyzőkönyv", days_ago=0):
        witness = witness or self.me
        with self.factory() as session:
            row = meeting_minutes_model.MeetingMinutes(
                group_id=group_id, subject=subject, status=status,
                meeting_date=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago))
            session.add(row)
            session.flush()
            session.add(meeting_participant_model.MeetingParticipant(
                minutes_id=row.id, user_id=witness, role=Role.WITNESS, approval_status=approval))
            session.commit()
            return row.id

    def pending(self, **kwargs):
        return pending_module.ListPendingWitnessMinutesAllGroups(ip=IP, user_id=self.me, **kwargs)


@pytest.fixture()
def world(session_factory):
    return _World(session_factory)


def _ids(result):
    return {item.id for item in result["minutes"]}


def test_only_groups_where_i_have_read_and_approve_are_included(world):
    visible = world.minutes(world.full_group)
    world.minutes(world.reader_group)      # csak read
    world.minutes(world.approver_group)    # csak approve: a tartalmat nem olvashatná
    world.minutes(world.foreign_group)     # nem tag

    result = world.pending()

    assert _ids(result) == {visible}
    assert result["minutes"][0].group_id == world.full_group
    assert (result["total_minutes"], result["total_pages"], result["current_page"]) == (1, 1, 1)


def test_minutes_from_several_groups_are_listed_together_newest_first(world):
    second_full_group = world._group_for_me([READ, APPROVE])
    older = world.minutes(world.full_group, days_ago=5)
    newer = world.minutes(second_full_group, days_ago=1)

    result = world.pending()

    assert [item.id for item in result["minutes"]] == [newer, older]


def test_only_pending_votes_on_pending_approval_minutes_count(world):
    waiting = world.minutes(world.full_group)
    world.minutes(world.full_group, approval=Approval.APPROVED)           # már szavaztam
    world.minutes(world.full_group, status=Status.DRAFT)                  # még nincs lezárva
    world.minutes(world.full_group, status=Status.APPROVED)               # már kész
    world.minutes(world.full_group, witness=world.other)                  # más a hitelesítő

    assert _ids(world.pending()) == {waiting}


def test_a_user_who_left_the_group_no_longer_sees_its_minutes(world, session_factory):
    world.minutes(world.full_group, subject="Titkos tárgy")
    with session_factory() as session:
        session.query(group_members_models.GroupMembers).filter(
            group_members_models.GroupMembers.group_id == world.full_group,
            group_members_models.GroupMembers.user_id == world.me).delete()
        session.commit()

    assert world.pending()["minutes"] == []


def test_a_user_who_lost_the_approve_right_no_longer_sees_the_minutes(world, session_factory):
    world.minutes(world.full_group)
    with session_factory() as session:
        session.query(group_role_permission_model.GroupRolePermission).filter(
            group_role_permission_model.GroupRolePermission.group_permission_id
            == world.permission_ids[APPROVE]).delete()
        session.commit()

    assert world.pending()["minutes"] == []


def test_an_inactive_user_sees_nothing(world, session_factory):
    world.minutes(world.full_group)
    with session_factory() as session:
        session.get(user_model.User, world.me).is_active = False
        session.commit()

    assert world.pending()["minutes"] == []


def test_pagination_and_validation(world):
    for index in range(3):
        world.minutes(world.full_group, days_ago=index)

    page = world.pending(page_number=2, load_number=2)
    assert (len(page["minutes"]), page["total_minutes"], page["total_pages"], page["current_page"]) == (1, 3, 2, 2)

    for bad in ({"page_number": 0}, {"load_number": 0}, {"load_number": 101}):
        with pytest.raises(Exception) as exc_info:
            world.pending(**bad)
        assert exc_info.value.status_code == 422
