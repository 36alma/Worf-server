"""Jegyzőkönyv állapotgép (finalize/witness vote/revise/restore) unit tesztjei."""
import datetime
import importlib
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.group.group_roles_model import GroupRoles  # noqa: E402
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402
from models import (  # noqa: E402
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")
create_minutes_module = importlib.import_module("services.minutes.utils.create.minutes")
create_agenda_module = importlib.import_module("services.minutes.utils.create.agenda_item")
create_participant_module = importlib.import_module("services.minutes.utils.create.participant")
create_attachment_module = importlib.import_module("services.minutes.utils.create.attachment")
delete_minutes_module = importlib.import_module("services.minutes.utils.delete.minutes")
get_all_module = importlib.import_module("services.minutes.utils.get.all")
get_list_module = importlib.import_module("services.minutes.utils.get.list")
get_versions_module = importlib.import_module("services.minutes.utils.get.versions")
modify_minutes_module = importlib.import_module("services.minutes.utils.modify.minutes")
modify_agenda_module = importlib.import_module("services.minutes.utils.modify.agenda_item")

IP = "127.0.0.1"

_ALL_MODULES = (
    minutes_module,
    create_minutes_module,
    create_agenda_module,
    create_participant_module,
    create_attachment_module,
    delete_minutes_module,
    get_all_module,
    get_list_module,
    get_versions_module,
    modify_minutes_module,
    modify_agenda_module,
)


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
            meeting_minutes_model.MeetingMinutes.__table__,
            MeetingMinutesTag.__table__,
            meeting_minutes_history_model.MeetingMinutesHistory.__table__,
            meeting_agenda_item_model.MeetingAgendaItem.__table__,
            meeting_participant_model.MeetingParticipant.__table__,
            GroupMembers.__table__,
            GroupRoles.__table__,
            meeting_attachment_model.MeetingAttachment.__table__,
        ],
    )
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _no_real_notifications():
    with (
        patch.object(minutes_module, "Notifiers") as mock_notifiers_cls,
        patch.object(minutes_module, "GetGroupName", return_value="Teszt csoport"),
    ):
        mock_notifiers_cls.return_value = AsyncMock()
        yield mock_notifiers_cls


@pytest.fixture()
def service(monkeypatch, session_factory):
    for module in _ALL_MODULES:
        monkeypatch.setattr(module, "SessionLocal", session_factory)
    monkeypatch.setattr(minutes_module.eligibility, "UserHasGroupPermissions", lambda **_: True)
    monkeypatch.setattr(minutes_module.eligibility, "EligibleUserIds", lambda **kwargs: set(kwargs["user_ids"]))
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create_minutes(service, group_id):
    return service.create(
        ip=IP, group_id=group_id, subject="Állapotgép teszt",
        meeting_date=_now(), actor_user_id=uuid.uuid4(),
        minute_taker_id=uuid.uuid4(),
    )


def _add_witness(service, minutes_id, group_id, user_id):
    return service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role="WITNESS",
        actor_user_id=uuid.uuid4(), user_id=user_id,
    )


def test_finalize_requires_at_least_one_witness(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 422


def test_finalize_moves_to_pending_approval(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness_id = uuid.uuid4()
    _add_witness(service, minutes_id, group_id, witness_id)

    schema = service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert schema.status == meeting_minutes_model.MeetingMinutesStatus.PENDING_APPROVAL.value

    with session_factory() as session:
        db_witness = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
            meeting_participant_model.MeetingParticipant.user_id == witness_id,
        ).first()
        assert db_witness.approval_status == meeting_participant_model.MeetingParticipantApprovalStatus.PENDING


def test_finalize_only_from_draft(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    _add_witness(service, minutes_id, group_id, uuid.uuid4())
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 422


def test_non_witness_cannot_cast_vote_even_with_permission(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    _add_witness(service, minutes_id, group_id, uuid.uuid4())
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    not_a_witness = uuid.uuid4()
    with pytest.raises(Exception) as exc_info:
        service.cast_witness_vote(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=not_a_witness,
            decision="APPROVE",
        )
    assert getattr(exc_info.value, "status_code", None) == 403


def test_two_witnesses_both_must_approve_before_status_flips(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness_a = uuid.uuid4()
    witness_b = uuid.uuid4()
    _add_witness(service, minutes_id, group_id, witness_a)
    _add_witness(service, minutes_id, group_id, witness_b)
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    schema_after_first = service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_a, decision="APPROVE")
    assert schema_after_first.status == meeting_minutes_model.MeetingMinutesStatus.PENDING_APPROVAL.value

    schema_after_second = service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_b, decision="APPROVE")
    assert schema_after_second.status == meeting_minutes_model.MeetingMinutesStatus.APPROVED.value


def test_rejection_resets_all_witnesses_to_pending_and_status_to_draft(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness_a = uuid.uuid4()
    witness_b = uuid.uuid4()
    _add_witness(service, minutes_id, group_id, witness_a)
    _add_witness(service, minutes_id, group_id, witness_b)
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_a, decision="APPROVE")

    schema = service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_b,
        decision="REJECT", reason="Hiányos napirend",
    )
    assert schema.status == meeting_minutes_model.MeetingMinutesStatus.DRAFT.value
    assert schema.rejection_reason == "Hiányos napirend"

    with session_factory() as session:
        witnesses = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).all()
        assert all(
            w.approval_status == meeting_participant_model.MeetingParticipantApprovalStatus.PENDING
            for w in witnesses
        )


def test_vote_only_valid_in_pending_approval(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness = uuid.uuid4()
    _add_witness(service, minutes_id, group_id, witness)

    with pytest.raises(Exception) as exc_info:
        service.cast_witness_vote(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness, decision="APPROVE")
    assert getattr(exc_info.value, "status_code", None) == 422


def test_revise_clones_children_and_archives_old_version(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)
    witness = uuid.uuid4()
    _add_witness(service, minutes_id, group_id, witness)
    service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Napirendi pont", actor_user_id=uuid.uuid4(),
        content_html="<p>Napirendi pont szövege</p>",
    )
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness, decision="APPROVE")

    new_minutes_id = service.revise(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert new_minutes_id != minutes_id

    with session_factory() as session:
        old = session.get(meeting_minutes_model.MeetingMinutes, minutes_id)
        assert old.status == meeting_minutes_model.MeetingMinutesStatus.ARCHIVED

        new = session.get(meeting_minutes_model.MeetingMinutes, new_minutes_id)
        assert new.status == meeting_minutes_model.MeetingMinutesStatus.DRAFT
        assert new.version == 2
        assert new.root_minutes_id == minutes_id

        new_agenda_items = session.query(meeting_agenda_item_model.MeetingAgendaItem).filter(
            meeting_agenda_item_model.MeetingAgendaItem.minutes_id == new_minutes_id).all()
        assert len(new_agenda_items) == 1
        assert new_agenda_items[0].title == "Napirendi pont"
        assert new_agenda_items[0].content_html == "<p>Napirendi pont szövege</p>"


def test_revise_only_from_approved(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.revise(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 422


def _approve(service, minutes_id, group_id, witness):
    service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness, decision="APPROVE")


def _approved_minutes_with_agenda(service, group_id, witness):
    """APPROVED (1. verzió) jegyzőkönyv egyetlen "Eredeti" napirendi ponttal."""
    minutes_id = _create_minutes(service, group_id)
    _add_witness(service, minutes_id, group_id, witness)
    service.add_agenda_item(
        ip=IP, minutes_id=minutes_id, group_id=group_id, sort_order=1,
        title="Eredeti", actor_user_id=uuid.uuid4(), content_html="<p>Eredeti szöveg</p>",
    )
    _approve(service, minutes_id, group_id, witness)
    return minutes_id


def _agenda_items(session_factory, minutes_id):
    with session_factory() as session:
        return session.query(meeting_agenda_item_model.MeetingAgendaItem).filter(
            meeting_agenda_item_model.MeetingAgendaItem.minutes_id == minutes_id).all()


def _status_of(session_factory, minutes_id):
    with session_factory() as session:
        return session.get(meeting_minutes_model.MeetingMinutes, minutes_id).status


def _history_actions(session_factory, minutes_id):
    with session_factory() as session:
        rows = session.query(meeting_minutes_history_model.MeetingMinutesHistory).filter(
            meeting_minutes_history_model.MeetingMinutesHistory.minutes_id == minutes_id).all()
        return {row.action_type: row for row in rows}


def test_restore_creates_new_draft_from_archived_version(service, session_factory):
    Status = meeting_minutes_model.MeetingMinutesStatus
    Action = meeting_minutes_history_model.MeetingMinutesHistoryActionType
    group_id = uuid.uuid4()
    witness = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, witness)

    # 2. verzió: megváltoztatott napirendi pont, jóváhagyva.
    v2 = service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    v2_agenda = _agenda_items(session_factory, v2)[0]
    service.modify_agenda_item(
        ip=IP, agenda_item_id=v2_agenda.id, group_id=group_id, actor_user_id=uuid.uuid4(),
        title="Módosított", content_html="<p>Módosított szöveg</p>")
    _approve(service, v2, group_id, witness)
    assert _status_of(session_factory, v2) == Status.APPROVED

    v3 = service.restore(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())

    with session_factory() as session:
        restored = session.get(meeting_minutes_model.MeetingMinutes, v3)
        assert restored.status == Status.DRAFT
        assert restored.version == 3
        assert restored.root_minutes_id == v1
    restored_agenda = _agenda_items(session_factory, v3)
    assert [(item.title, item.content_html) for item in restored_agenda] == [
        ("Eredeti", "<p>Eredeti szöveg</p>")]

    # A forrásverzió érintetlen, a korábbi APPROVED verzió ARCHIVED lett.
    assert _status_of(session_factory, v1) == Status.ARCHIVED
    assert _status_of(session_factory, v2) == Status.ARCHIVED
    assert [item.title for item in _agenda_items(session_factory, v1)] == ["Eredeti"]

    restored_history = _history_actions(session_factory, v3)
    assert restored_history[Action.RESTORED].old_value == str(v1)
    assert _history_actions(session_factory, v2)[Action.ARCHIVED_FOR_REVISION].new_value == str(v3)


def test_restored_version_can_go_through_approval_again(service, session_factory):
    group_id = uuid.uuid4()
    witness = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, witness)
    v2 = service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    _approve(service, v2, group_id, witness)

    v3 = service.restore(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    _approve(service, v3, group_id, witness)

    assert _status_of(session_factory, v3) == meeting_minutes_model.MeetingMinutesStatus.APPROVED


def test_restore_rejected_while_version_in_progress(service, session_factory):
    group_id = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, uuid.uuid4())
    service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())  # v2 DRAFT

    with pytest.raises(Exception) as exc_info:
        service.restore(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 422

    with session_factory() as session:
        assert session.query(meeting_minutes_model.MeetingMinutes).count() == 2


def test_restore_only_from_archived(service):
    group_id = uuid.uuid4()
    draft_id = _create_minutes(service, group_id)
    approved_id = _approved_minutes_with_agenda(service, group_id, uuid.uuid4())

    for minutes_id in (draft_id, approved_id):
        with pytest.raises(Exception) as exc_info:
            service.restore(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
        assert getattr(exc_info.value, "status_code", None) == 422


def test_restore_after_deleted_draft_takes_next_free_version(service, session_factory):
    group_id = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, uuid.uuid4())
    draft = service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    service.delete(ip=IP, minutes_id=draft, group_id=group_id, actor_user_id=uuid.uuid4())

    restored = service.restore(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())

    with session_factory() as session:
        row = session.get(meeting_minutes_model.MeetingMinutes, restored)
        assert row.version == 2
        assert row.root_minutes_id == v1
        assert row.status == meeting_minutes_model.MeetingMinutesStatus.DRAFT


def test_restore_wrong_group_not_found(service):
    group_id = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, uuid.uuid4())
    service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.restore(ip=IP, minutes_id=v1, group_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 404


def test_list_versions_returns_whole_chain_newest_first(service):
    group_id = uuid.uuid4()
    witness = uuid.uuid4()
    v1 = _approved_minutes_with_agenda(service, group_id, witness)
    v2 = service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    _approve(service, v2, group_id, witness)
    v3 = service.restore(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())
    _create_minutes(service, group_id)  # másik lánc, nem szerepelhet a listában

    for any_version in (v1, v2, v3):
        versions = service.list_versions(ip=IP, minutes_id=any_version, group_id=group_id)
        assert [(v.id, v.version, v.status) for v in versions] == [
            (v3, 3, "DRAFT"), (v2, 2, "ARCHIVED"), (v1, 1, "ARCHIVED")]


def test_list_versions_wrong_group_not_found(service):
    group_id = uuid.uuid4()
    minutes_id = _create_minutes(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.list_versions(ip=IP, minutes_id=minutes_id, group_id=uuid.uuid4())
    assert getattr(exc_info.value, "status_code", None) == 404
