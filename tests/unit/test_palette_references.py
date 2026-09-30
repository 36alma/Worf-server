"""`/` parancs hivatkozás-chipek kinyerése és az önhivatkozás-tiltás unit tesztjei."""
import uuid

import pytest

from conftest import _prepare_env

_prepare_env()

from services.files.utils.get.files_id import FileID  # noqa: E402
from services.minutes.utils.get.cover import MeetingMinutesIDCorver  # noqa: E402
from services.palette.references import (  # noqa: E402
    EnsureNoSelfReference,
    ExtractReferences,
    Reference,
)
from services.post.utils.get.post_id_cover import PostIDCover  # noqa: E402
from services.task.utils.get.cover import TaskIDCorver  # noqa: E402


def _chip(ref_type: str, raw_id: str) -> str:
    return f'<span data-command-type="{ref_type}" data-command-id="{raw_id}">x</span>'


def _encoded_ids():
    ids = {name: uuid.uuid4() for name in ("task", "event", "post", "minutes", "file")}
    raw = {
        "task": TaskIDCorver().encode(ids["task"]),
        "event": str(ids["event"]),
        "post": PostIDCover().encode(ids["post"]),
        "minutes": MeetingMinutesIDCorver().encode(ids["minutes"]),
        "file": FileID().encode(ids["file"]),
    }
    return ids, raw


def test_extract_reads_every_reference_type():
    ids, raw = _encoded_ids()
    html = "<p>" + "".join(_chip(t, raw[t]) for t in raw) + "</p>"
    assert ExtractReferences(html) == {Reference(t, ids[t]) for t in ids}


def test_extract_ignores_unknown_type_and_forged_or_missing_id():
    _, raw = _encoded_ids()
    html = (
        _chip("create_task", raw["task"])          # régi MCP-eszköznév, nem hivatkozható típus
        + _chip("task", "hamisitott-id")           # nem dekódolható
        + _chip("event", "nem-uuid")               # nem UUID
        + '<span data-command-type="file">x</span>'  # hiányzó id
    )
    assert ExtractReferences(html) == set()


def test_extract_empty_input():
    assert ExtractReferences(None) == set()
    assert ExtractReferences("") == set()


@pytest.mark.parametrize("owner_type", ["task", "event", "post", "minutes", "file"])
def test_self_reference_is_rejected_for_every_type(owner_type):
    ids, raw = _encoded_ids()
    html = _chip(owner_type, raw[owner_type])
    with pytest.raises(Exception) as exc_info:
        EnsureNoSelfReference(html, owner_type, ids[owner_type], ip="127.0.0.1")
    assert getattr(exc_info.value, "status_code", None) == 422


def test_self_reference_among_other_references_is_rejected():
    ids, raw = _encoded_ids()
    html = _chip("task", raw["task"]) + _chip("file", raw["file"])
    with pytest.raises(Exception) as exc_info:
        EnsureNoSelfReference(html, "file", ids["file"], ip="127.0.0.1")
    assert getattr(exc_info.value, "status_code", None) == 422


def test_reference_to_another_item_of_same_type_is_allowed():
    _, raw = _encoded_ids()
    other_file_id = uuid.uuid4()
    EnsureNoSelfReference(_chip("file", raw["file"]), "file", other_file_id, ip="127.0.0.1")


def test_same_uuid_but_different_type_is_not_self_reference():
    shared = uuid.uuid4()
    html = _chip("event", str(shared))
    EnsureNoSelfReference(html, "task", shared, ip="127.0.0.1")


def test_no_references_never_fails():
    EnsureNoSelfReference(None, "post", uuid.uuid4())
    EnsureNoSelfReference("<p>sima szöveg</p>", "post", uuid.uuid4())


def test_minutes_may_reference_another_minutes():
    ids, raw = _encoded_ids()
    other_minutes_id = uuid.uuid4()
    html = _chip("minutes", raw["minutes"])
    assert ExtractReferences(html) == {Reference("minutes", ids["minutes"])}
    EnsureNoSelfReference(html, "minutes", other_minutes_id, ip="127.0.0.1")
