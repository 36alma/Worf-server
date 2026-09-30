"""Rich text HTML szanitizálás unit tesztjei (7. fázis: @mention/`/`parancs)."""
from conftest import _prepare_env

_prepare_env()

from services.minutes.utils.richtext.sanitize import PlainTextToRichTextHtml, SanitizeRichTextHtml  # noqa: E402


def test_sanitize_strips_script_tag_and_content():
    result = SanitizeRichTextHtml("<p>Szöveg <script>alert(1)</script> vége</p>")
    assert result is not None
    assert "<script" not in result
    assert "alert" not in result
    assert "Szöveg" in result and "vége" in result


def test_sanitize_strips_javascript_href_scheme():
    result = SanitizeRichTextHtml('<a href="javascript:alert(1)">kattints</a>')
    assert result == "<a>kattints</a>"


def test_sanitize_keeps_https_href():
    result = SanitizeRichTextHtml('<a href="https://example.com">link</a>')
    assert result == '<a href="https://example.com">link</a>'


def test_sanitize_keeps_mention_span_with_data_attributes():
    html = '<span data-mention-type="user" data-mention-id="abc123">@Teszt Elek</span>'
    assert SanitizeRichTextHtml(html) == html


def test_sanitize_strips_onclick_from_mention_span():
    html = '<span onclick="alert(1)" data-mention-type="user" data-mention-id="x">tag</span>'
    result = SanitizeRichTextHtml(html)
    assert result is not None
    assert "onclick" not in result
    assert 'data-mention-id="x"' in result


def test_sanitize_keeps_reference_chip_for_catalog_types():
    for ref_type in ("task", "event", "post", "minutes", "file"):
        html = f'<span data-command-type="{ref_type}" data-command-id="abc">x</span>'
        assert SanitizeRichTextHtml(html) == html


def test_sanitize_drops_command_type_outside_catalog():
    result = SanitizeRichTextHtml('<span data-command-type="create_group" data-command-id="abc">x</span>')
    assert result is not None
    assert "data-command-type" not in result
    assert "create_group" not in result


def test_sanitize_none_passthrough():
    assert SanitizeRichTextHtml(None) is None


def test_plain_text_to_html_escapes_and_wraps_paragraphs():
    result = PlainTextToRichTextHtml("Első bekezdés.\n\nMásodik <b>bekezdés</b> & más.")
    assert result == "<p>Első bekezdés.</p><p>Második &lt;b&gt;bekezdés&lt;/b&gt; &amp; más.</p>"


def test_plain_text_to_html_none_and_blank():
    assert PlainTextToRichTextHtml(None) is None
    assert PlainTextToRichTextHtml("   ") is None
