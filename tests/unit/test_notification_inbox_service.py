"""Inbox: titkosított tárolás (AAD-kötéssel), dedupe, kurzor-lapozás, láthatóság a csoportjog alapján, IDOR-védelem,
olvasott/archivált/törölt jelölések, OPEN akció és a takarítás."""
import datetime
import importlib

import pytest
from fastapi import HTTPException

from notification_world import EVENT_READ, IP, UTC, World

from conf.notifiers.structures.group.newgroupeventincalendar import NewGroupEventInCalendar  # noqa: E402
from conf.notifiers.structures.group.user_removed_from_group import UserRemovedFromGroup  # noqa: E402
from models import NotificationInboxItem  # noqa: E402

create_module = importlib.import_module("services.notifiers.inbox.create")
read_module = importlib.import_module("services.notifiers.inbox.read")
mark_module = importlib.import_module("services.notifiers.inbox.mark")
action_module = importlib.import_module("services.notifiers.inbox.action")
purge_module = importlib.import_module("services.notifiers.inbox.purge")
cover_module = importlib.import_module("services.notifiers.inbox.cover")

CreateInboxItems = create_module.CreateInboxItems
ListInboxItems = read_module.ListInboxItems
NotificationIDCorver = cover_module.NotificationIDCorver


@pytest.fixture()
def world(monkeypatch):
    w = World()
    w.patch(monkeypatch)
    yield w
    w.dispose()


@pytest.fixture()
def scene(world):
    group_id = world.group("Csoport")
    me, other = world.user("me"), world.user("other")
    world.join(group_id, me, [EVENT_READ])
    world.join(group_id, other, [EVENT_READ])
    return {"group_id": group_id, "me": me, "other": other}


def _event(receivers, group_id, name="Csapatépítő", dedupe_key=None):
    return NewGroupEventInCalendar(
        receiver_user_id=receivers, calendar_name="Naptár", group_name="Csoport",
        event_name=name, event_date="2026-10-01 10:00",
    ).with_context(group_id=group_id, entity_type="event", dedupe_key=dedupe_key)


def test_content_is_encrypted_at_rest_and_listed_as_plain_text(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name="<b>Buli</b> & társai"), [scene["me"]])

    row = world.inbox_rows(scene["me"])[0]
    assert "Buli" not in row.title_enc and "Buli" not in row.body_enc
    item = ListInboxItems(IP, scene["me"])["items"][0]
    assert item["title"] == "Új esemény: <b>Buli</b> & társai"  # plain text, nem HTML-escape-elt
    assert item["group_name"] == "Csoport"
    assert item["read"] is False and item["action"] is None


def test_ciphertext_moved_to_another_row_is_not_shown(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name="Titkos"), [scene["me"]])
    CreateInboxItems(IP, _event([scene["other"]], scene["group_id"], name="Nyilvános"), [scene["other"]])
    mine = world.inbox_rows(scene["me"])[0]
    with world.factory() as session:
        session.query(NotificationInboxItem).filter_by(user_id=scene["other"]).update(
            {"title_enc": mine.title_enc, "body_enc": mine.body_enc})
        session.commit()

    assert ListInboxItems(IP, scene["other"])["items"] == []


def test_dedupe_key_updates_existing_item(world, scene):
    first = _event([scene["me"]], scene["group_id"], name="Első", dedupe_key="event_invitation:x")
    CreateInboxItems(IP, first, [scene["me"]])
    item_id = world.inbox_rows(scene["me"])[0].id
    mark_module.MarkInboxRead(IP, scene["me"], [NotificationIDCorver().encode(item_id)], all_items=False, read=True)

    second = _event([scene["me"]], scene["group_id"], name="Második", dedupe_key="event_invitation:x")
    CreateInboxItems(IP, second, [scene["me"]])

    rows = world.inbox_rows(scene["me"])
    assert [row.id for row in rows] == [item_id]
    item = ListInboxItems(IP, scene["me"])["items"][0]
    assert item["title"] == "Új esemény: Második"
    assert item["read"] is False


def test_cursor_pagination(scene):
    for name in ("A", "B", "C"):
        CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name=name), [scene["me"]])

    first = ListInboxItems(IP, scene["me"], load_number=2)
    second = ListInboxItems(IP, scene["me"], before=first["next_before"], load_number=2)

    assert [item["title"] for item in first["items"]] == ["Új esemény: C", "Új esemény: B"]
    assert [item["title"] for item in second["items"]] == ["Új esemény: A"]
    assert second["next_before"] is None


def test_invalid_cursor_is_rejected(scene):
    with pytest.raises(HTTPException) as exc:
        ListInboxItems(IP, scene["me"], before="nem-kurzor")
    assert exc.value.status_code == 422


def test_items_disappear_when_membership_or_permission_is_lost(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"]), [scene["me"]])
    removed = UserRemovedFromGroup(receiver_user_id=scene["me"], group_name="Csoport").with_context(
        group_id=scene["group_id"])
    CreateInboxItems(IP, removed, [scene["me"]])
    assert read_module.CountUnreadInboxItems(IP, scene["me"]) == {"unread": 2}

    world.leave(scene["group_id"], scene["me"])

    items = ListInboxItems(IP, scene["me"])["items"]
    assert [item["notification_type"] for item in items] == ["UserRemovedFromGroup"]
    assert read_module.CountUnreadInboxItems(IP, scene["me"]) == {"unread": 1}


def test_member_without_read_permission_does_not_see_group_items(world, scene):
    no_role = world.user("no_role")
    world.join(scene["group_id"], no_role)
    CreateInboxItems(IP, _event([no_role], scene["group_id"]), [no_role])

    assert ListInboxItems(IP, no_role)["items"] == []


def test_filters_unread_archived_and_category(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name="A"), [scene["me"]])
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name="B"), [scene["me"]])
    a_id, b_id = [NotificationIDCorver().encode(row.id) for row in sorted(
        world.inbox_rows(scene["me"]), key=lambda row: row.created_at)]
    mark_module.MarkInboxRead(IP, scene["me"], [a_id], all_items=False, read=True)
    mark_module.ArchiveInboxItems(IP, scene["me"], [b_id], archived=True)

    assert ListInboxItems(IP, scene["me"], filter_name="unread")["items"] == []
    assert [i["title"] for i in ListInboxItems(IP, scene["me"])["items"]] == ["Új esemény: A"]
    assert [i["title"] for i in ListInboxItems(IP, scene["me"], filter_name="archived")["items"]] == ["Új esemény: B"]
    assert ListInboxItems(IP, scene["me"], category="TASK")["items"] == []


def test_foreign_ids_are_silently_ignored(world, scene):
    CreateInboxItems(IP, _event([scene["other"]], scene["group_id"]), [scene["other"]])
    foreign_id = NotificationIDCorver().encode(world.inbox_rows(scene["other"])[0].id)

    assert mark_module.MarkInboxRead(IP, scene["me"], [foreign_id], all_items=False, read=True) == {"updated": 0}
    assert mark_module.DeleteInboxItems(IP, scene["me"], [foreign_id]) == {"updated": 0}
    assert mark_module.MarkInboxRead(IP, scene["me"], [], all_items=True, read=True) == {"updated": 0}
    assert ListInboxItems(IP, scene["other"])["items"][0]["read"] is False


def test_tampered_or_raw_ids_are_rejected(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"]), [scene["me"]])
    raw_id = str(world.inbox_rows(scene["me"])[0].id)

    with pytest.raises(HTTPException) as exc:
        mark_module.DeleteInboxItems(IP, scene["me"], [raw_id])
    assert exc.value.status_code == 422


def test_mark_all_read_and_delete(world, scene):
    for name in ("A", "B"):
        CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name=name), [scene["me"]])

    assert mark_module.MarkInboxRead(IP, scene["me"], [], all_items=True, read=True) == {"updated": 2}
    assert read_module.CountUnreadInboxItems(IP, scene["me"]) == {"unread": 0}

    ids = [item["notification_id"] for item in ListInboxItems(IP, scene["me"])["items"]]
    assert mark_module.DeleteInboxItems(IP, scene["me"], ids) == {"updated": 2}
    assert ListInboxItems(IP, scene["me"])["items"] == []


def test_open_marks_read_and_foreign_item_is_not_found(world, scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"]), [scene["me"]])
    CreateInboxItems(IP, _event([scene["other"]], scene["group_id"]), [scene["other"]])
    my_id = ListInboxItems(IP, scene["me"])["items"][0]["notification_id"]
    foreign_id = ListInboxItems(IP, scene["other"])["items"][0]["notification_id"]

    opened = action_module.ExecuteInboxAction(IP, scene["me"], my_id, "OPEN")
    assert opened["target"]["entity_type"] == "event"
    assert ListInboxItems(IP, scene["me"])["items"][0]["read"] is True

    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["me"], foreign_id, "OPEN")
    assert exc.value.status_code == 404


def test_action_not_belonging_to_item_is_rejected(scene):
    CreateInboxItems(IP, _event([scene["me"]], scene["group_id"]), [scene["me"]])
    my_id = ListInboxItems(IP, scene["me"])["items"][0]["notification_id"]

    with pytest.raises(HTTPException) as exc:
        action_module.ExecuteInboxAction(IP, scene["me"], my_id, "ACCEPT")
    assert exc.value.status_code == 422


def test_purge_removes_old_and_long_deleted_items(world, scene):
    for name in ("régi", "kukás", "friss"):
        CreateInboxItems(IP, _event([scene["me"]], scene["group_id"], name=name), [scene["me"]])
    now = datetime.datetime.now(UTC)
    rows = sorted(world.inbox_rows(scene["me"]), key=lambda row: row.created_at)
    with world.factory() as session:
        session.query(NotificationInboxItem).filter_by(id=rows[0].id).update(
            {"created_at": now - datetime.timedelta(days=200)})
        session.query(NotificationInboxItem).filter_by(id=rows[1].id).update(
            {"deleted_at": now - datetime.timedelta(days=40)})
        session.commit()

    assert purge_module.PurgeExpiredInboxItems(retention_days=180, trash_days=30) == 2
    assert [row.id for row in world.inbox_rows(scene["me"])] == [rows[2].id]
