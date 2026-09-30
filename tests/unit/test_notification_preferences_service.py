"""Értesítési beállítások (kivételek): katalógus-whitelist, csoporttagság, idempotencia, korlátok, visszaállítás."""
import importlib

import pytest
from fastapi import HTTPException

from notification_world import IP, World

from conf.notifiers.catalog import NotificationTypeInfo  # noqa: E402
from models import NotificationChannel, NotificationOptOut  # noqa: E402
from schemas.IN import NotificationPreferenceChange  # noqa: E402
from services.group.utils.get.group_id import GroupID  # noqa: E402

preferences = importlib.import_module("services.notifiers.preferences.preferences")


@pytest.fixture()
def world(monkeypatch):
    w = World()
    w.patch(monkeypatch)
    yield w
    w.dispose()


@pytest.fixture()
def me(world):
    return world.user("me")


def _change(notification_type="NewGroupEventInCalendar", channel="MAIL", group_id=None, enabled=False):
    return NotificationPreferenceChange(
        notification_type=notification_type, channel=channel, group_id=group_id, enabled=enabled)


def _rows(world, user_id):
    with world.factory() as session:
        return session.query(NotificationOptOut).filter_by(user_id=user_id).all()


def test_catalog_marks_security_types_as_not_configurable(me):
    result = preferences.GetNotificationPreferences(IP, me)

    by_type = {item["notification_type"]: item for item in result["types"]}
    assert by_type["NewGroupEventInCalendar"]["configurable"] is True
    assert "INBOX" in by_type["NewGroupEventInCalendar"]["channels"]
    assert by_type["EmailMFA"]["configurable"] is False
    assert by_type["NewDevice"]["configurable"] is False
    assert result["opt_outs"] == []


def test_disable_is_idempotent_and_enable_removes_the_exception(world, me):
    preferences.SetNotificationPreferences(IP, me, [_change()])
    result = preferences.SetNotificationPreferences(IP, me, [_change()])

    assert len(_rows(world, me)) == 1
    assert result["opt_outs"] == [{
        "notification_type": "NewGroupEventInCalendar", "channel": "MAIL", "group_id": None, "group_name": None}]

    preferences.SetNotificationPreferences(IP, me, [_change(enabled=True)])
    assert _rows(world, me) == []


def test_group_scoped_exception_requires_membership(world, me):
    mine, foreign = world.group("Enyém"), world.group("Idegen")
    world.join(mine, me)

    result = preferences.SetNotificationPreferences(IP, me, [_change(group_id=GroupID().encode(mine))])
    assert result["opt_outs"][0]["group_name"] == "Enyém"
    assert GroupID().decode(result["opt_outs"][0]["group_id"]) == mine

    with pytest.raises(HTTPException) as exc:
        preferences.SetNotificationPreferences(IP, me, [_change(group_id=GroupID().encode(foreign))])
    assert exc.value.status_code == 422
    assert len(_rows(world, me)) == 1


def test_invalid_group_id_is_rejected(me):
    with pytest.raises(HTTPException) as exc:
        preferences.SetNotificationPreferences(IP, me, [_change(group_id="nem-kodolt")])
    assert exc.value.status_code == 422


@pytest.mark.parametrize("notification_type", ["NemLetezo", "EmailMFA", "LoginNotifier"])
def test_unknown_or_security_type_is_rejected(world, me, notification_type):
    with pytest.raises(HTTPException) as exc:
        preferences.SetNotificationPreferences(IP, me, [_change(notification_type=notification_type)])
    assert exc.value.status_code == 422
    assert _rows(world, me) == []


def test_channel_not_supported_by_type_is_rejected(monkeypatch, me):
    mail_only = NotificationTypeInfo(
        notification_type="MailOnly", category="SYSTEM", label="Csak mail",
        channels=(NotificationChannel.MAIL,), configurable=True, required_group_permission=None, action_kind=None)
    monkeypatch.setattr(preferences, "GetNotificationTypeInfo", lambda name: mail_only)

    with pytest.raises(HTTPException) as exc:
        preferences.SetNotificationPreferences(IP, me, [_change(notification_type="MailOnly", channel="PUSH")])
    assert exc.value.status_code == 422


def test_batch_is_all_or_nothing(world, me):
    foreign = world.group("Idegen")

    with pytest.raises(HTTPException):
        preferences.SetNotificationPreferences(IP, me, [
            _change(channel="MAIL"),
            _change(channel="PUSH", group_id=GroupID().encode(foreign)),
        ])
    assert _rows(world, me) == []


def test_per_user_row_limit(monkeypatch, world, me):
    monkeypatch.setattr(preferences, "MAX_OPT_OUTS_PER_USER", 1)
    preferences.SetNotificationPreferences(IP, me, [_change(channel="MAIL")])

    with pytest.raises(HTTPException) as exc:
        preferences.SetNotificationPreferences(IP, me, [_change(channel="PUSH")])
    assert exc.value.status_code == 409
    assert len(_rows(world, me)) == 1


def test_exceptions_of_left_groups_are_not_listed(world, me):
    group_id = world.group()
    world.join(group_id, me)
    preferences.SetNotificationPreferences(IP, me, [_change(group_id=GroupID().encode(group_id))])
    world.leave(group_id, me)

    assert preferences.GetNotificationPreferences(IP, me)["opt_outs"] == []


def test_reset_all_or_one_group(world, me):
    group_id = world.group()
    world.join(group_id, me)
    preferences.SetNotificationPreferences(IP, me, [
        _change(channel="MAIL"), _change(channel="PUSH", group_id=GroupID().encode(group_id))])

    preferences.ResetNotificationPreferences(IP, me, group_id=GroupID().encode(group_id))
    assert [(row.channel, row.group_id) for row in _rows(world, me)] == [(NotificationChannel.MAIL, None)]

    preferences.ResetNotificationPreferences(IP, me)
    assert _rows(world, me) == []


def test_other_users_exceptions_are_untouched(world, me):
    other = world.user("other")
    preferences.SetNotificationPreferences(IP, other, [_change()])

    preferences.ResetNotificationPreferences(IP, me)

    assert len(_rows(world, other)) == 1
    assert preferences.GetNotificationPreferences(IP, me)["opt_outs"] == []
