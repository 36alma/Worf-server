"""Jegyzőkönyvvezető-kötelezőség, hitelesítő-szabályok, recall, viewer és "rám váró" lista tesztjei."""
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
    Files,
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)

minutes_module = importlib.import_module("services.minutes.minutes")

IP = "127.0.0.1"
Status = meeting_minutes_model.MeetingMinutesStatus
Action = meeting_minutes_history_model.MeetingMinutesHistoryActionType
Approval = meeting_participant_model.MeetingParticipantApprovalStatus

_MODULE_NAMES = (
    "services.minutes.minutes",
    "services.minutes.utils.create.minutes",
    "services.minutes.utils.create.agenda_item",
    "services.minutes.utils.create.participant",
    "services.minutes.utils.delete.participant",
    "services.minutes.utils.delete.minutes",
    "services.minutes.utils.get.all",
    "services.minutes.utils.get.list",
    "services.minutes.utils.get.versions",
    "services.minutes.utils.get.pending_witness",
    "services.minutes.utils.modify.minutes",
    "services.minutes.utils.modify.participant",
)


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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
            Files.__table__,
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
def denied():
    """Azok a felhasználók, akiknek (a stub szerint) NINCS csoport-jogosultságuk."""
    return set()


@pytest.fixture()
def service(monkeypatch, session_factory, denied):
    for module_name in _MODULE_NAMES:
        monkeypatch.setattr(importlib.import_module(module_name), "SessionLocal", session_factory)
    monkeypatch.setattr(
        minutes_module.eligibility, "UserHasGroupPermissions",
        lambda **kwargs: kwargs["user_id"] not in denied)
    monkeypatch.setattr(
        minutes_module.eligibility, "EligibleUserIds",
        lambda **kwargs: {user_id for user_id in kwargs["user_ids"] if user_id not in denied})
    monkeypatch.setattr(importlib.import_module("services.minutes.utils.get.all"), "GetUserFullName", lambda **_: None)
    return minutes_module.MeetingMinutesServices()


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _create(service, group_id, taker=None):
    return service.create(
        ip=IP, group_id=group_id, subject="Szabály teszt", meeting_date=_now(),
        actor_user_id=uuid.uuid4(), minute_taker_id=taker or uuid.uuid4(),
    )


def _add(service, minutes_id, group_id, role, user_id=None, display_name=None):
    return service.add_participant(
        ip=IP, minutes_id=minutes_id, group_id=group_id, role=role,
        actor_user_id=uuid.uuid4(), user_id=user_id, display_name=display_name)


def _finalize(service, minutes_id, group_id):
    return service.finalize(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())


def _assert_rejected(exc_info, code):
    assert (exc_info.value.status_code, exc_info.value.detail) == (422, code)


def _decode_participant_ids(encoded_ids):
    cover = importlib.import_module("services.minutes.utils.get.cover").MeetingMinutesIDCorver()
    return [cover.decode(encoded) for encoded in encoded_ids]


def _status(session_factory, minutes_id):
    with session_factory() as session:
        return session.get(meeting_minutes_model.MeetingMinutes, minutes_id).status


# ----------------------------------------------------------------------
# Jegyzőkönyvvezető
# ----------------------------------------------------------------------

def test_create_rejects_ineligible_minute_taker(service, denied):
    taker = uuid.uuid4()
    denied.add(taker)

    with pytest.raises(Exception) as exc_info:
        _create(service, uuid.uuid4(), taker=taker)
    _assert_rejected(exc_info, "minutes.minute_taker_not_eligible")


def test_modify_validates_new_minute_taker(service, denied, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    good, bad = uuid.uuid4(), uuid.uuid4()
    denied.add(bad)

    service.modify(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), minute_taker_id=good)
    with session_factory() as session:
        assert session.get(meeting_minutes_model.MeetingMinutes, minutes_id).minute_taker_id == good

    with pytest.raises(Exception) as exc_info:
        service.modify(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), minute_taker_id=bad)
    _assert_rejected(exc_info, "minutes.minute_taker_not_eligible")


def test_modify_without_minute_taker_keeps_existing_one(service, session_factory):
    group_id = uuid.uuid4()
    taker = uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)

    service.modify(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), subject="Új tárgy")

    with session_factory() as session:
        assert session.get(meeting_minutes_model.MeetingMinutes, minutes_id).minute_taker_id == taker


def test_minute_taker_cannot_be_set_to_an_existing_witness(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    witness = uuid.uuid4()
    _add(service, minutes_id, group_id, "WITNESS", user_id=witness)

    with pytest.raises(Exception) as exc_info:
        service.modify(
            ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4(), minute_taker_id=witness)
    _assert_rejected(exc_info, "minutes.minute_taker_is_witness")


# ----------------------------------------------------------------------
# Hitelesítő felvétele
# ----------------------------------------------------------------------

def test_witness_must_be_registered_user(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        _add(service, minutes_id, group_id, "WITNESS", display_name="Külsős Kata")
    _assert_rejected(exc_info, "minutes.witness_requires_registered_user")


def test_witness_cannot_be_the_minute_taker(service):
    group_id = uuid.uuid4()
    taker = uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)

    with pytest.raises(Exception) as exc_info:
        _add(service, minutes_id, group_id, "WITNESS", user_id=taker)
    _assert_rejected(exc_info, "minutes.witness_is_minute_taker")


def test_witness_must_be_eligible(service, denied):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    reader_only = uuid.uuid4()
    denied.add(reader_only)

    with pytest.raises(Exception) as exc_info:
        _add(service, minutes_id, group_id, "WITNESS", user_id=reader_only)
    _assert_rejected(exc_info, "minutes.witness_not_eligible")


def test_other_roles_are_not_restricted(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    _add(service, minutes_id, group_id, "ATTENDEE", display_name="Külsős Kata")
    _add(service, minutes_id, group_id, "witness", user_id=uuid.uuid4())


def test_modify_participant_to_witness_is_validated(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    external = _add(service, minutes_id, group_id, "ATTENDEE", display_name="Külsős Kata")
    internal = _add(service, minutes_id, group_id, "ATTENDEE", user_id=uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.modify_participant(
            ip=IP, participant_id=external, group_id=group_id, actor_user_id=uuid.uuid4(), role="WITNESS")
    _assert_rejected(exc_info, "minutes.witness_requires_registered_user")

    service.modify_participant(
        ip=IP, participant_id=internal, group_id=group_id, actor_user_id=uuid.uuid4(), role="WITNESS")
    with session_factory() as session:
        row = session.get(meeting_participant_model.MeetingParticipant, internal)
        assert row.role == meeting_participant_model.MeetingParticipantRole.WITNESS


def test_ensure_participant_allowed_is_usable_before_creating_anything(service, denied):
    group_id = uuid.uuid4()
    bad = uuid.uuid4()
    denied.add(bad)

    with pytest.raises(Exception) as exc_info:
        service.ensure_participant_allowed(
            ip=IP, group_id=group_id, role="WITNESS", user_id=bad, minute_taker_id=uuid.uuid4())
    _assert_rejected(exc_info, "minutes.witness_not_eligible")
    service.ensure_participant_allowed(
        ip=IP, group_id=group_id, role="ATTENDEE", user_id=bad, minute_taker_id=uuid.uuid4())


# ----------------------------------------------------------------------
# Lezárás (finalize) újraellenőrzése
# ----------------------------------------------------------------------

def test_finalize_requires_minute_taker_for_legacy_rows(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    _add(service, minutes_id, group_id, "WITNESS", user_id=uuid.uuid4())
    with session_factory() as session:
        session.get(meeting_minutes_model.MeetingMinutes, minutes_id).minute_taker_id = None
        session.commit()

    with pytest.raises(Exception) as exc_info:
        _finalize(service, minutes_id, group_id)
    _assert_rejected(exc_info, "minutes.minute_taker_required")
    assert _status(session_factory, minutes_id) == Status.DRAFT


def test_finalize_requires_a_witness_with_stable_code(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        _finalize(service, minutes_id, group_id)
    _assert_rejected(exc_info, "minutes.witness_required")


def test_finalize_rechecks_witness_eligibility(service, denied, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    witness = uuid.uuid4()
    _add(service, minutes_id, group_id, "WITNESS", user_id=witness)

    denied.add(witness)  # a felvétel óta elvesztette a jogosultságát
    with pytest.raises(Exception) as exc_info:
        _finalize(service, minutes_id, group_id)

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail["code"] == "minutes.witness_not_eligible"
    with session_factory() as session:
        participant_id = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.user_id == witness).one().id
    assert [issue["code"] for issue in exc_info.value.detail["issues"]] == ["minutes.witness_not_eligible"]
    assert _decode_participant_ids(
        [issue["participant_id"] for issue in exc_info.value.detail["issues"]]) == [participant_id]
    assert _status(session_factory, minutes_id) == Status.DRAFT


def test_finalize_rejects_external_witness_left_over_from_import(service, session_factory):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    with session_factory() as session:  # a régi (szabály előtti) adat: külsős WITNESS
        session.add(meeting_participant_model.MeetingParticipant(
            minutes_id=minutes_id, display_name="Külsős Kata",
            role=meeting_participant_model.MeetingParticipantRole.WITNESS, approval_status=Approval.PENDING))
        session.commit()

    with pytest.raises(Exception) as exc_info:
        _finalize(service, minutes_id, group_id)
    assert exc_info.value.detail["code"] == "minutes.witness_requires_registered_user"
    assert [issue["code"] for issue in exc_info.value.detail["issues"]] == [
        "minutes.witness_requires_registered_user"]


# ----------------------------------------------------------------------
# Recall
# ----------------------------------------------------------------------

def _pending_minutes(service, group_id, witnesses):
    minutes_id = _create(service, group_id)
    for witness in witnesses:
        _add(service, minutes_id, group_id, "WITNESS", user_id=witness)
    _finalize(service, minutes_id, group_id)
    return minutes_id


def test_recall_returns_to_draft_and_resets_witnesses(service, session_factory):
    group_id = uuid.uuid4()
    witness_a, witness_b = uuid.uuid4(), uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [witness_a, witness_b])
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_a, decision="APPROVE")

    schema = service.recall(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())

    assert schema.status == Status.DRAFT.value
    with session_factory() as session:
        witnesses = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).all()
        assert all(w.approval_status == Approval.PENDING and w.approved_at is None for w in witnesses)
        actions = {row.action_type for row in session.query(
            meeting_minutes_history_model.MeetingMinutesHistory).filter(
            meeting_minutes_history_model.MeetingMinutesHistory.minutes_id == minutes_id).all()}
        assert Action.RECALLED in actions


def test_recall_only_from_pending_approval(service):
    group_id = uuid.uuid4()
    draft_id = _create(service, group_id)

    with pytest.raises(Exception) as exc_info:
        service.recall(ip=IP, minutes_id=draft_id, group_id=group_id, actor_user_id=uuid.uuid4())
    _assert_rejected(exc_info, "minutes.recall_invalid_state")


def test_recall_is_the_way_out_of_a_stuck_review(service, denied, session_factory):
    """Egy hitelesítő elvesztette a jogosultságát: recall -> hitelesítő cseréje -> újra lezárás."""
    group_id = uuid.uuid4()
    stuck, replacement = uuid.uuid4(), uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [stuck])
    denied.add(stuck)

    service.recall(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=uuid.uuid4())
    with session_factory() as session:
        stuck_participant_id = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.user_id == stuck).one().id
    service.remove_participant(
        ip=IP, participant_id=stuck_participant_id, group_id=group_id, actor_user_id=uuid.uuid4())
    _add(service, minutes_id, group_id, "WITNESS", user_id=replacement)
    _finalize(service, minutes_id, group_id)
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=replacement, decision="APPROVE")

    assert _status(session_factory, minutes_id) == Status.APPROVED


# ----------------------------------------------------------------------
# Viewer blokk a get-ben
# ----------------------------------------------------------------------

def test_get_viewer_for_pending_witness(service):
    group_id = uuid.uuid4()
    witness = uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [witness])

    viewer = service.get(ip=IP, minutes_id=minutes_id, group_id=group_id, viewer_user_id=witness).viewer

    assert (viewer.is_witness, viewer.can_vote, viewer.my_approval_status) == (True, True, "PENDING")


def test_get_viewer_shows_own_vote_and_still_allows_changing_it(service):
    group_id = uuid.uuid4()
    witness_a, witness_b = uuid.uuid4(), uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [witness_a, witness_b])
    service.cast_witness_vote(
        ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=witness_a, decision="APPROVE")

    viewer = service.get(ip=IP, minutes_id=minutes_id, group_id=group_id, viewer_user_id=witness_a).viewer

    assert (viewer.is_witness, viewer.can_vote, viewer.my_approval_status) == (True, True, "APPROVED")


def test_get_viewer_cannot_vote_when_not_witness_or_not_pending_or_no_permission(service, denied):
    group_id = uuid.uuid4()
    witness = uuid.uuid4()
    draft_id = _create(service, group_id)
    _add(service, draft_id, group_id, "WITNESS", user_id=witness)
    pending_id = _pending_minutes(service, group_id, [witness])

    stranger = service.get(ip=IP, minutes_id=pending_id, group_id=group_id, viewer_user_id=uuid.uuid4()).viewer
    assert (stranger.is_witness, stranger.can_vote, stranger.my_approval_status) == (False, False, None)

    in_draft = service.get(ip=IP, minutes_id=draft_id, group_id=group_id, viewer_user_id=witness).viewer
    assert (in_draft.is_witness, in_draft.can_vote) == (True, False)

    denied.add(witness)
    no_permission = service.get(ip=IP, minutes_id=pending_id, group_id=group_id, viewer_user_id=witness).viewer
    assert (no_permission.is_witness, no_permission.can_vote) == (True, False)


def test_get_without_viewer_leaves_viewer_empty(service):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)

    assert service.get(ip=IP, minutes_id=minutes_id, group_id=group_id).viewer is None


# ----------------------------------------------------------------------
# "Rám váró" szavazások
# ----------------------------------------------------------------------

def test_pending_witness_list_contains_only_minutes_waiting_for_me(service):
    group_id = uuid.uuid4()
    me, other = uuid.uuid4(), uuid.uuid4()

    waiting = _pending_minutes(service, group_id, [me, other])
    already_voted = _pending_minutes(service, group_id, [me, other])
    service.cast_witness_vote(
        ip=IP, minutes_id=already_voted, group_id=group_id, actor_user_id=me, decision="APPROVE")
    _pending_minutes(service, group_id, [other])                       # nem én vagyok a hitelesítő
    draft = _create(service, group_id)                                 # még nem lett lezárva
    _add(service, draft, group_id, "WITNESS", user_id=me)
    _pending_minutes(service, uuid.uuid4(), [me])                      # másik csoport

    result = service.list_pending_witness_minutes(ip=IP, group_id=group_id, user_id=me)

    assert [item.id for item in result["minutes"]] == [waiting]
    assert (result["total_minutes"], result["total_pages"], result["current_page"]) == (1, 1, 1)


def test_pending_witness_list_paginates_and_validates(service):
    group_id = uuid.uuid4()
    me = uuid.uuid4()
    for _ in range(3):
        _pending_minutes(service, group_id, [me])

    page = service.list_pending_witness_minutes(ip=IP, group_id=group_id, user_id=me, page_number=2, load_number=2)
    assert (len(page["minutes"]), page["total_minutes"], page["total_pages"]) == (1, 3, 2)

    with pytest.raises(Exception) as exc_info:
        service.list_pending_witness_minutes(ip=IP, group_id=group_id, user_id=me, load_number=101)
    assert exc_info.value.status_code == 422


# ----------------------------------------------------------------------
# Jelöltek
# ----------------------------------------------------------------------

def test_witness_candidates_exclude_taker_and_flag_existing_participants(service, monkeypatch):
    group_id = uuid.uuid4()
    taker, attendee, fresh = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)
    participant_id = _add(service, minutes_id, group_id, "ATTENDEE", user_id=attendee)
    captured = {}

    def fake_candidates(**kwargs):
        captured.update(kwargs)
        return [(attendee, "attendee", "Jelen Levente"), (fresh, "fresh", None)]

    monkeypatch.setattr(minutes_module.eligibility, "ListWitnessCandidates", fake_candidates)

    candidates = service.list_witness_candidates(
        ip=IP, minutes_id=minutes_id, group_id=group_id, query="le", limit=5)

    assert captured["exclude_user_id"] == taker
    assert (captured["group_id"], captured["query"], captured["limit"]) == (group_id, "le", 5)
    by_user = {c.user_id: c for c in candidates}
    assert (by_user[attendee].participant_id, by_user[attendee].participant_role) == (participant_id, "ATTENDEE")
    assert (by_user[fresh].participant_id, by_user[fresh].participant_role) == (None, None)


def test_witness_candidates_wrong_group_not_found(service):
    minutes_id = _create(service, uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.list_witness_candidates(ip=IP, minutes_id=minutes_id, group_id=uuid.uuid4())
    assert exc_info.value.status_code == 404


# ----------------------------------------------------------------------
# Összes hibás hitelesítő a finalize-nál, alkalmassági jelzők a get-ben, revise/restore figyelmeztetés
# ----------------------------------------------------------------------

def _participant_id(session_factory, user_id):
    with session_factory() as session:
        return session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.user_id == user_id).one().id


def test_finalize_returns_every_faulty_witness_not_just_the_first(service, denied, session_factory):
    group_id = uuid.uuid4()
    taker = uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)
    lost_permission, fine = uuid.uuid4(), uuid.uuid4()
    _add(service, minutes_id, group_id, "WITNESS", user_id=lost_permission)
    _add(service, minutes_id, group_id, "WITNESS", user_id=fine)
    with session_factory() as session:  # két régi (szabály előtti) hibás sor
        session.add(meeting_participant_model.MeetingParticipant(
            minutes_id=minutes_id, display_name="Külsős Kata",
            role=meeting_participant_model.MeetingParticipantRole.WITNESS, approval_status=Approval.PENDING))
        session.add(meeting_participant_model.MeetingParticipant(
            minutes_id=minutes_id, user_id=taker,
            role=meeting_participant_model.MeetingParticipantRole.WITNESS, approval_status=Approval.PENDING))
        session.commit()
        external_id = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.display_name == "Külsős Kata").one().id
        taker_participant_id = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.user_id == taker).one().id
    denied.add(lost_permission)

    with pytest.raises(Exception) as exc_info:
        _finalize(service, minutes_id, group_id)

    detail = exc_info.value.detail
    assert exc_info.value.status_code == 422
    assert detail["code"] == detail["issues"][0]["code"]
    reported = {
        participant_id: issue["code"]
        for participant_id, issue in zip(
            _decode_participant_ids([i["participant_id"] for i in detail["issues"]]), detail["issues"])
    }
    assert reported == {
        _participant_id(session_factory, lost_permission): "minutes.witness_not_eligible",
        external_id: "minutes.witness_requires_registered_user",
        taker_participant_id: "minutes.witness_is_minute_taker",
    }
    assert _status(session_factory, minutes_id) == Status.DRAFT


def test_get_marks_ineligible_witnesses_in_the_participants_panel(service, denied, session_factory):
    group_id = uuid.uuid4()
    taker = uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)
    good, drifted, attendee = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _add(service, minutes_id, group_id, "WITNESS", user_id=good)
    _add(service, minutes_id, group_id, "WITNESS", user_id=drifted)
    _add(service, minutes_id, group_id, "ATTENDEE", user_id=attendee)
    denied.add(drifted)

    participants = {
        p.user_id: p for p in service.get(ip=IP, minutes_id=minutes_id, group_id=group_id).participants}

    assert (participants[good].is_eligible, participants[good].eligibility_issue) == (True, None)
    assert (participants[drifted].is_eligible, participants[drifted].eligibility_issue) == (
        False, "minutes.witness_not_eligible")
    assert (participants[attendee].is_eligible, participants[attendee].eligibility_issue) == (None, None)


def test_get_reports_whether_the_minute_taker_is_still_eligible(service, denied, session_factory):
    group_id = uuid.uuid4()
    taker = uuid.uuid4()
    minutes_id = _create(service, group_id, taker=taker)

    assert service.get(ip=IP, minutes_id=minutes_id, group_id=group_id).minute_taker_is_eligible is True

    denied.add(taker)
    assert service.get(ip=IP, minutes_id=minutes_id, group_id=group_id).minute_taker_is_eligible is False

    with session_factory() as session:
        session.get(meeting_minutes_model.MeetingMinutes, minutes_id).minute_taker_id = None
        session.commit()
    assert service.get(ip=IP, minutes_id=minutes_id, group_id=group_id).minute_taker_is_eligible is None


def test_revise_copies_witnesses_and_list_witness_issues_flags_the_ineligible_one(
    service, denied, session_factory,
):
    group_id = uuid.uuid4()
    stays, drifts = uuid.uuid4(), uuid.uuid4()
    v1 = _pending_minutes(service, group_id, [stays, drifts])
    for witness in (stays, drifts):
        service.cast_witness_vote(
            ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=witness, decision="APPROVE")
    assert _status(session_factory, v1) == Status.APPROVED
    denied.add(drifts)

    v2 = service.revise(ip=IP, minutes_id=v1, group_id=group_id, actor_user_id=uuid.uuid4())  # nem blokkol

    issues = service.list_witness_issues(ip=IP, minutes_id=v2, group_id=group_id)
    with session_factory() as session:
        new_participant = session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == v2,
            meeting_participant_model.MeetingParticipant.user_id == drifts).one()
    assert [(issue.participant_id, issue.code.value) for issue in issues] == [
        (new_participant.id, "minutes.witness_not_eligible")]


def test_list_witness_issues_is_empty_when_everyone_is_fine(service):
    group_id = uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [uuid.uuid4(), uuid.uuid4()])

    assert service.list_witness_issues(ip=IP, minutes_id=minutes_id, group_id=group_id) == []


def test_list_witness_issues_wrong_group_not_found(service):
    minutes_id = _create(service, uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.list_witness_issues(ip=IP, minutes_id=minutes_id, group_id=uuid.uuid4())
    assert exc_info.value.status_code == 404


# ----------------------------------------------------------------------
# Jegyzőkönyvvezető-jelöltek
# ----------------------------------------------------------------------

def test_minute_taker_candidates_are_group_level_without_minutes_id(service, monkeypatch):
    group_id = uuid.uuid4()
    candidate = uuid.uuid4()
    captured = {}

    def fake_candidates(**kwargs):
        captured.update(kwargs)
        return [(candidate, "candidate", "Jelölt Jenő")]

    monkeypatch.setattr(minutes_module.eligibility, "ListMinuteTakerCandidates", fake_candidates)

    result = service.list_minute_taker_candidates(ip=IP, group_id=group_id, query="je", limit=7)

    assert result == [(candidate, "candidate", "Jelölt Jenő")]
    assert (captured["group_id"], captured["query"], captured["limit"]) == (group_id, "je", 7)
    assert list(captured["exclude_user_ids"]) == []


def test_minute_taker_candidates_exclude_the_current_witnesses(service, monkeypatch):
    group_id = uuid.uuid4()
    minutes_id = _create(service, group_id)
    witness, attendee = uuid.uuid4(), uuid.uuid4()
    _add(service, minutes_id, group_id, "WITNESS", user_id=witness)
    _add(service, minutes_id, group_id, "ATTENDEE", user_id=attendee)
    captured = {}
    monkeypatch.setattr(
        minutes_module.eligibility, "ListMinuteTakerCandidates", lambda **kwargs: captured.update(kwargs) or [])

    service.list_minute_taker_candidates(ip=IP, group_id=group_id, minutes_id=minutes_id)

    assert set(captured["exclude_user_ids"]) == {witness}


def test_minute_taker_candidates_wrong_group_not_found(service):
    minutes_id = _create(service, uuid.uuid4())

    with pytest.raises(Exception) as exc_info:
        service.list_minute_taker_candidates(ip=IP, group_id=uuid.uuid4(), minutes_id=minutes_id)
    assert exc_info.value.status_code == 404


# ----------------------------------------------------------------------
# Recall értesítés
# ----------------------------------------------------------------------

def _recall(service, minutes_id, group_id, actor, **kwargs):
    return service.recall(ip=IP, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor, **kwargs)


def test_recall_notifies_the_registered_witnesses_except_the_caller(service):
    group_id = uuid.uuid4()
    witness_a, witness_b, caller = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [witness_a, witness_b, caller])

    with patch.object(minutes_module, "MinutesRecalled") as notifier_cls:
        _recall(service, minutes_id, group_id, caller)

    notifier_cls.assert_called_once()
    kwargs = notifier_cls.call_args.kwargs
    assert set(kwargs["receiver_user_id"]) == {witness_a, witness_b}
    assert (kwargs["minutes_subject"], kwargs["group_name"]) == ("Szabály teszt", "Teszt csoport")


def test_recall_is_silent_with_notify_false(service):
    group_id = uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [uuid.uuid4()])

    with patch.object(minutes_module, "MinutesRecalled") as notifier_cls:
        schema = _recall(service, minutes_id, group_id, uuid.uuid4(), notify=False)

    notifier_cls.assert_not_called()
    assert schema.status == Status.DRAFT.value


def test_recall_does_not_notify_when_the_caller_is_the_only_witness(service):
    group_id = uuid.uuid4()
    caller = uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [caller])

    with patch.object(minutes_module, "MinutesRecalled") as notifier_cls:
        _recall(service, minutes_id, group_id, caller)

    notifier_cls.assert_not_called()


def test_recall_still_succeeds_when_the_notification_fails(service, session_factory, _no_real_notifications):
    group_id = uuid.uuid4()
    minutes_id = _pending_minutes(service, group_id, [uuid.uuid4()])
    _no_real_notifications.side_effect = RuntimeError("levelező leállt")

    schema = _recall(service, minutes_id, group_id, uuid.uuid4())

    assert schema.status == Status.DRAFT.value
    assert _status(session_factory, minutes_id) == Status.DRAFT


def test_recalled_notifier_is_registered_and_its_templates_exist():
    from pathlib import Path

    structures = importlib.import_module("conf.notifiers.structures")
    notifier = structures.MinutesRecalled
    assert notifier in structures.MessageOfType
    app_root = Path(__file__).resolve().parents[2] / "app"
    for template_root, template_file in (
        (notifier.mail_template_root, notifier.mail_template_file),
        (notifier.push_template_root, notifier.push_template_file),
        (notifier.telegram_template_root, notifier.telegram_template_file),
    ):
        assert (app_root / template_root / template_file).is_file()


# ----------------------------------------------------------------------
# Import: a résztvevő mellé rendelt user_id
# ----------------------------------------------------------------------

def test_import_participant_with_user_id_is_accepted_but_display_name_only_witness_is_not(service):
    """Az `import/confirm` a résztvevőknél fogad `user_id`-t (a review-lépésben a felhasználó tagot rendel a
    névhez); a szabály a létrehozás ELŐTT is ellenőrizhető (`ensure_participant_allowed`)."""
    group_id = uuid.uuid4()
    taker, member = uuid.uuid4(), uuid.uuid4()

    service.ensure_participant_allowed(
        ip=IP, group_id=group_id, role="WITNESS", user_id=member, minute_taker_id=taker)

    with pytest.raises(Exception) as exc_info:
        service.ensure_participant_allowed(
            ip=IP, group_id=group_id, role="WITNESS", user_id=None, minute_taker_id=taker)
    _assert_rejected(exc_info, "minutes.witness_requires_registered_user")


def test_witness_candidates_without_minutes_id_are_group_level(service, monkeypatch):
    """Az import review-lépésében még nincs jegyzőkönyv: csoport-szintű lista, résztvevő-jelzők nélkül."""
    group_id = uuid.uuid4()
    candidate = uuid.uuid4()
    captured = {}

    def fake_candidates(**kwargs):
        captured.update(kwargs)
        return [(candidate, "candidate", "Jelölt Jenő")]

    monkeypatch.setattr(minutes_module.eligibility, "ListWitnessCandidates", fake_candidates)

    result = service.list_witness_candidates(ip=IP, group_id=group_id, query="je")

    assert captured["exclude_user_id"] is None
    assert [(c.user_id, c.participant_id, c.participant_role) for c in result] == [(candidate, None, None)]
