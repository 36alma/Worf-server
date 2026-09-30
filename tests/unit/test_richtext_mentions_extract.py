"""`@mention` kinyerés HTML-ből unit tesztjei (7. fázis)."""
import uuid

from conftest import _prepare_env

_prepare_env()

from services.minutes.utils.richtext.mentions import ExtractMentionsFromHtml  # noqa: E402
from services.user.utils.get.user_id_corver import UserID  # noqa: E402

_codec = UserID()


def test_extract_single_mention():
    user_id = uuid.uuid4()
    token = _codec.encode(user_id)
    html = f'<p>Szia <span data-mention-type="user" data-mention-id="{token}">@Teszt</span>!</p>'
    assert ExtractMentionsFromHtml(html) == {user_id}


def test_extract_multiple_mentions_deduplicated():
    user_id = uuid.uuid4()
    token = _codec.encode(user_id)
    html = (
        f'<span data-mention-type="user" data-mention-id="{token}">@A</span>'
        f'<span data-mention-type="user" data-mention-id="{token}">@A megint</span>'
    )
    assert ExtractMentionsFromHtml(html) == {user_id}


def test_extract_ignores_non_user_mention_type():
    html = '<span data-mention-type="group" data-mention-id="whatever">@csoport</span>'
    assert ExtractMentionsFromHtml(html) == set()


def test_extract_ignores_malformed_mention_id():
    html = '<span data-mention-type="user" data-mention-id="not-a-valid-token">@x</span>'
    assert ExtractMentionsFromHtml(html) == set()


def test_extract_empty_and_none():
    assert ExtractMentionsFromHtml(None) == set()
    assert ExtractMentionsFromHtml("") == set()
    assert ExtractMentionsFromHtml("<p>Nincs mention itt.</p>") == set()
