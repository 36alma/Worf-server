"""Az értesítések címzettjeinek szűrése: aktív felhasználók, a kiváltó kihagyása, csoportjogosultság (fail-closed),
felhasználói kivételek csatornánként, valamint a teljes kiküldés (inbox + külső csatornák) a `Notifiers`-en át."""
import asyncio
import importlib

import pytest

from notification_world import EVENT_READ, IP, FakeChannels, World

from conf.notifiers.structures.auth.newdevice import NewDevice  # noqa: E402
from conf.notifiers.structures.group.newgroupeventincalendar import NewGroupEventInCalendar  # noqa: E402
from models import NotificationChannel  # noqa: E402

recipients_module = importlib.import_module("services.notifiers.Main.recipients")
notifiers_module = importlib.import_module("services.notifiers.Main.notifiers")
ResolveRecipients = recipients_module.ResolveRecipients
Notifiers = notifiers_module.Notifiers
ALL_CHANNELS = ["mail", "push", "telegram", "inbox"]


@pytest.fixture()
def world(monkeypatch):
    w = World()
    w.patch(monkeypatch)
    yield w
    w.dispose()


@pytest.fixture()
def scene(world):
    group_id = world.group()
    other_group = world.group("Másik")
    users = {
        "reader": world.user("reader", telegram_id=111, push=True),
        "no_role": world.user("no_role"),
        "outsider": world.user("outsider"),
        "inactive": world.user("inactive", active=False),
        "actor": world.user("actor"),
    }
    world.join(group_id, users["reader"], [EVENT_READ])
    world.join(group_id, users["no_role"])
    world.join(other_group, users["outsider"], [EVENT_READ])
    world.join(group_id, users["inactive"], [EVENT_READ])
    world.join(group_id, users["actor"], [EVENT_READ])
    return {"group_id": group_id, "other_group": other_group, **users}


def _event_notifier(receivers, group_id=None, actor=None):
    notifier = NewGroupEventInCalendar(
        receiver_user_id=receivers, calendar_name="Naptár", group_name="Csoport",
        event_name="Csapatépítő", event_date="2026-10-01 10:00")
    return notifier.with_context(group_id=group_id, entity_type="event", actor_user_id=actor)


def _everyone(scene):
    return [scene[name] for name in ("reader", "no_role", "outsider", "inactive", "actor")]


def test_only_active_authorized_non_actor_members_receive(scene):
    notifier = _event_notifier(_everyone(scene), group_id=scene["group_id"], actor=scene["actor"])

    result = ResolveRecipients(ip=IP, message_obj=notifier, channels=ALL_CHANNELS)()

    for channel in ALL_CHANNELS:
        assert getattr(result, channel) == [scene["reader"]]


def test_missing_group_context_fails_closed(scene):
    notifier = _event_notifier(_everyone(scene), group_id=None)

    result = ResolveRecipients(ip=IP, message_obj=notifier, channels=ALL_CHANNELS)()

    assert result.mail == result.push == result.telegram == result.inbox == []


def test_opt_outs_apply_per_channel_and_group(world, scene):
    reader, group_id = scene["reader"], scene["group_id"]
    world.opt_out(reader, "NewGroupEventInCalendar", NotificationChannel.MAIL)  # minden csoportra
    world.opt_out(reader, "NewGroupEventInCalendar", NotificationChannel.TELEGRAM, group_id)  # csak erre
    world.opt_out(reader, "NewGroupEventInCalendar", NotificationChannel.PUSH, scene["other_group"])  # másikra
    world.opt_out(reader, "TaskDone", NotificationChannel.INBOX)  # másik típusra

    result = ResolveRecipients(
        ip=IP, message_obj=_event_notifier([reader], group_id=group_id), channels=ALL_CHANNELS)()

    assert result.mail == []
    assert result.telegram == []
    assert result.push == [reader]
    assert result.inbox == [reader]


def test_security_notification_ignores_opt_outs(world, scene):
    reader = scene["reader"]
    world.opt_out(reader, "NewDevice", NotificationChannel.MAIL)
    notifier = NewDevice(receiver_user_id=reader, ip="1.2.3.4", device_type="web", fullname="Olvasó")

    result = ResolveRecipients(ip=IP, message_obj=notifier, channels=ALL_CHANNELS)()

    assert result.mail == [reader]


def test_group_send_skips_inactive_member_instead_of_failing(monkeypatch, world, scene):
    channels = FakeChannels()
    channels.install(monkeypatch)
    notifier = _event_notifier([scene["reader"], scene["inactive"]], group_id=scene["group_id"])

    asyncio.run(Notifiers(ip=IP, types=["mail", "push", "telegram"], message_obj=notifier)())

    assert channels.mail == [[scene["reader"]]]
    assert channels.push == [[scene["reader"]]]
    assert channels.telegram == [111]
    assert [row.user_id for row in world.inbox_rows()] == [scene["reader"]]


def test_inbox_opt_out_skips_inbox_but_keeps_mail(monkeypatch, world, scene):
    channels = FakeChannels()
    channels.install(monkeypatch)
    world.opt_out(scene["reader"], "NewGroupEventInCalendar", NotificationChannel.INBOX)

    asyncio.run(Notifiers(
        ip=IP, types=["mail"], message_obj=_event_notifier([scene["reader"]], group_id=scene["group_id"]))())

    assert channels.mail == [[scene["reader"]]]
    assert world.inbox_rows() == []


def test_unauthorized_recipients_get_nothing_on_any_channel(monkeypatch, world, scene):
    channels = FakeChannels()
    channels.install(monkeypatch)
    notifier = _event_notifier([scene["no_role"], scene["outsider"]], group_id=scene["group_id"])

    asyncio.run(Notifiers(ip=IP, types=["mail", "push", "telegram"], message_obj=notifier)())

    assert channels.mail == channels.push == []
    assert channels.telegram == []
    assert world.inbox_rows() == []


def test_explicit_inbox_type_without_inbox_mode_is_rejected(scene):
    from fastapi import HTTPException

    notifier = NewDevice(receiver_user_id=scene["reader"], ip="1.2.3.4", device_type="web", fullname="Olvasó")
    NewDevice.inbox_mode = False
    try:
        with pytest.raises(HTTPException) as exc:
            Notifiers(ip=IP, types=["inbox"], message_obj=notifier)
        assert exc.value.status_code == 412
    finally:
        NewDevice.inbox_mode = True


def test_context_is_not_leaked_into_template_data(scene):
    notifier = _event_notifier([scene["reader"]], group_id=scene["group_id"], actor=scene["actor"])

    assert "context" not in notifier.data
    assert scene["actor"] not in notifier.data.values()
