"""A consent oldal scope-katalógusa: csoportosítás és magyar megnevezés (csak megjelenítés)."""
import importlib
import re
from pathlib import Path

from conftest import _prepare_env

_prepare_env()

scope_catalog = importlib.import_module("services.oauth.scope_catalog")

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def _flatten(groups) -> list[str]:
    return [item.scope for group in groups for item in group.scopes]


def test_groups_by_prefix_in_fixed_order_with_hungarian_titles():
    groups = scope_catalog.group_scopes(
        ["post.get.global", "openid", "group.create", "post.create.global", "files.read",
         "file.upload.global", "global.calendar.event.create"])

    assert [(g.key, g.title) for g in groups] == [
        ("base", "Fiók és bejelentkezés"),
        ("group", "Csoportok"),
        ("post", "Bejegyzések"),
        ("global.calendar", "Naptár"),
        ("file", "Fájlok"),
    ]
    post = next(g for g in groups if g.key == "post")
    assert [i.scope for i in post.scopes] == ["post.get.global", "post.create.global"]


def test_known_scope_gets_short_hungarian_label():
    [group] = scope_catalog.group_scopes(["post.create.global"])

    assert group.scopes[0].label == "Bejegyzés létrehozása"


def test_unknown_scope_keeps_raw_id_in_a_group_named_after_its_prefix_after_known_ones():
    groups = scope_catalog.group_scopes(["media.upload", "user.delete.user", "custom"])

    assert [g.key for g in groups] == ["base", "user", "media"]
    media = groups[-1]
    assert media.title == "Media"
    assert media.scopes[0].label == "media.upload"
    assert groups[0].scopes[0].label == "custom"


def test_grouping_neither_drops_nor_adds_scopes():
    scopes = ["openid", "group.create", "x.y", "post.get.global", "offline_access", "group.create"]

    assert sorted(_flatten(scope_catalog.group_scopes(scopes))) == sorted(scopes)
    assert scope_catalog.group_scopes([]) == []


def test_every_seeded_permission_has_a_label():
    # A scope-vocabulárium a permissions táblából jön (scopes.get_supported_scopes) —
    # minden alapértelmezett jogosultságnak legyen olvasható magyar megnevezése.
    source = (APP_DIR / "conf" / "default" / "permission.py").read_text(encoding="utf-8")
    seeded = re.findall(r'name="([a-z_.]+)"', source)

    assert len(seeded) > 40
    missing = [name for name in seeded
               if scope_catalog.group_scopes([name])[0].scopes[0].label == name]
    assert missing == []
