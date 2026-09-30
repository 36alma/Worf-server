"""Eseménymeghívás végponttól végpontig: meghívás → értesítés (csak a meghívottnak, a meghívónak nem) → inbox-elem
élő akció-állapottal → elfogadás/elutasítás az inboxból ugyanazon a domain-kódúton, mint a REST route.
Ellenőrzi a jogosultság (RSVP jog) és a relevancia (lemondott, elkezdődött, máshol megválaszolt) eseteit is."""
import datetime
import importlib
import uuid

import pytest
from fastapi import HTTPException

from notification_world import EVENT_READ, EVENT_RSVP, IP, UTC, FakeChannels, World

from schemas.IN import CreateEventInvitation, RespondEventInvitation  # noqa: E402
from services.group.utils.get.group_id import GroupID  # noqa: E402
from services.user.utils.get.user_id_corver import UserID  # noqa: E402

group_module = importlib.import_module("services.group.group")
read_module = importlib.import_module("services.notifiers.inbox.read")
action_module = importlib.import_module("services.notifiers.inbox.action")


@pytest.fixture()
def world(monkeypatch):
    w = World()
    w.patch(monkeypatch)
    monkeypatch.setattr(group_module, "AccessTokenUserID", lambda ip, access_token: uuid.UUID(access_token))
    monkeypatch.setattr(group_module, "GetGroupName", lambda ip, group_id: "Csoport")
    monkeypatch.setattr(group_module, "GetUserFullName", lambda ip, user_id: "Meghívó Márta")
    yield w
    w.dispose()


@pytest.fixture()
def channels(monkeypatch):
    fake = FakeChannels()
    fake.install(monkeypatch)
    return fake


@pytest.fixture()
def scene(world, channels):
    group_id = world.group("Csoport")
    calendar_id = world.calendar(group_id)
    event_id = world.event(calendar_id)
    leader, invitee, viewer = world.user("leader"), world.user("invitee"), world.user("viewer")
    world.join(group_id, leader, [EVENT_READ, EVENT_RSVP])
    world.join(group_id, invitee, [EVENT_READ, EVENT_RSVP])
    world.join(group_id, viewer, [EVENT_READ])  # láthatja az eseményt, de válaszolni nem jogosult
    return {"group_id": group_id, "event_id": event_id, "leader": leader, "invitee": invitee, "viewer": viewer}


def _invite(scene, user_key="invitee"):
    group_module.Group().createeventinvitation(ip=IP, group=CreateEventInvitation(
        Bearer=str(scene["leader"]), group_id=GroupID().encode(scene["group_id"]),
        group_calendar_event_id=str(scene["event_id"]), invited_user_id=UserID().encode(scene[user_key])))


def _respond_via_rest(scene, status, user_key="invitee"):
    group_module.Group().respondeventinvitation(ip=IP, group=RespondEventInvitation(
        Bearer=str(scene[user_key]), group_id=GroupID().encode(scene["group_id"]),
        group_calendar_event_id=str(scene["event_id"]), status=status))


def _only_item(user_id):
    items = read_module.ListInboxItems(IP, user_id)["items"]
    assert len(items) == 1
    return items[0]


def test_invitation_notifies_only_the_invitee_with_pending_action(world, scene, channels):
    _invite(scene)

    assert channels.mail == [[scene["invitee"]]]
    assert read_module.ListInboxItems(IP, scene["leader"])["items"] == []
    item = _only_item(scene["invitee"])
    assert item["notification_type"] == "EventInvitationReceived"
    assert item["title"] == "Meghívás: Csapatépítő"
    assert item["entity"] == {"type": "event", "id": str(scene["event_id"])}
    assert UserID().decode(item["actor"]["user_id"]) == scene["leader"]
    assert item["action"] == {
        "kind": "EVENT_INVITATION", "status": "PENDING", "available": ["ACCEPT", "DECLINE"], "result": None}


def test_accept_from_inbox_uses_domain_path_and_completes(world, scene):
    _invite(scene)
    item = _only_item(scene["invitee"])

    result = action_module.ExecuteInboxAction(IP, scene["invitee"], item["notification_id"], "ACCEPT")

    assert result["result"] == "ACCEPTED"
    assert world.invitation_status(scene["event_id"], scene["invitee"]) == "ACCEPTED"
    assert world.rsvp_status(scene["event_id"], scene["invitee"]) == "GOING"
    item = _only_item(scene["invitee"])
    assert item["read"] is True
    assert item["action"]["status"] == "COMPLETED" and item["action"]["result"] == "ACCEPTED"

    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["invitee"], item["notification_id"], "ACCEPT")
    assert exc.value.status_code == 409


def test_decline_sets_not_going(world, scene):
    _invite(scene)

    action_module.ExecuteInboxAction(IP, scene["invitee"], _only_item(scene["invitee"])["notification_id"], "DECLINE")

    assert world.invitation_status(scene["event_id"], scene["invitee"]) == "DECLINED"
    assert world.rsvp_status(scene["event_id"], scene["invitee"]) == "NOT_GOING"


def test_invitee_without_rsvp_permission_sees_no_buttons_and_cannot_act(world, scene):
    _invite(scene, user_key="viewer")
    item = _only_item(scene["viewer"])

    assert item["action"]["status"] == "FORBIDDEN"
    assert item["action"]["available"] == []
    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["viewer"], item["notification_id"], "ACCEPT")
    assert exc.value.status_code == 403
    assert world.invitation_status(scene["event_id"], scene["viewer"]) == "PENDING"


def test_other_user_cannot_act_on_someone_elses_invitation(scene):
    _invite(scene)
    item = _only_item(scene["invitee"])

    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["leader"], item["notification_id"], "ACCEPT")
    assert exc.value.status_code == 404


def test_removed_member_loses_item_and_action(world, scene):
    _invite(scene)
    item = _only_item(scene["invitee"])
    world.leave(scene["group_id"], scene["invitee"])

    assert read_module.ListInboxItems(IP, scene["invitee"])["items"] == []
    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["invitee"], item["notification_id"], "ACCEPT")
    assert exc.value.status_code == 404


@pytest.mark.parametrize("change", [
    {"is_cancelled": True},
    {"start_at": (datetime.datetime.now(UTC) - datetime.timedelta(hours=1)).replace(tzinfo=None)},
])
def test_cancelled_or_started_event_expires_the_action(world, scene, change):
    _invite(scene)
    world.update_event(scene["event_id"], **change)

    item = _only_item(scene["invitee"])
    assert item["action"]["status"] == "EXPIRED"
    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["invitee"], item["notification_id"], "ACCEPT")
    assert exc.value.status_code == 409
    # A REST route ugyanígy elutasítja.
    with pytest.raises(HTTPException) as exc:
        _respond_via_rest(scene, "ACCEPTED")
    assert exc.value.status_code == 409
    assert world.invitation_status(scene["event_id"], scene["invitee"]) == "PENDING"


def test_answer_via_calendar_is_reflected_in_inbox(scene):
    _invite(scene)
    _respond_via_rest(scene, "DECLINED")

    item = _only_item(scene["invitee"])
    assert item["action"]["status"] == "COMPLETED"
    assert item["action"]["result"] == "DECLINED"
    assert read_module.ListInboxItems(IP, scene["invitee"], filter_name="actionable")["items"] == []


def test_reinvite_after_decline_reopens_the_same_item(world, scene):
    _invite(scene)
    first_id = _only_item(scene["invitee"])["notification_id"]
    action_module.ExecuteInboxAction(IP, scene["invitee"], first_id, "DECLINE")

    _invite(scene)

    rows = world.inbox_rows(scene["invitee"])
    assert len(rows) == 1
    item = _only_item(scene["invitee"])
    assert item["action"]["status"] == "PENDING"
    assert item["read"] is False
