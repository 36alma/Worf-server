"""A consent oldal renderelése: csoportosított, összecsukható scope-lista, dialog-a11y, és
hogy a formok továbbra is csak request_id-t + action-t küldenek (a működés nem változott)."""
import importlib
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from conftest import _prepare_env

_prepare_env()

scope_catalog = importlib.import_module("services.oauth.scope_catalog")
authorize_route = importlib.import_module("api.v1.oauth.authorize_route")

_TEMPLATES = Path(__file__).resolve().parents[2] / "app" / "conf" / "templates" / "oauth"
SCOPES = ["openid", "offline_access", "group.create", "post.create.global", "post.get.global",
          "media.upload"]


def _render(scopes: list[str]) -> str:
    env = Environment(loader=FileSystemLoader(str(_TEMPLATES)), autoescape=True)
    ctx = authorize_route._consent_ctx("req-123", {  # pyright: ignore[reportPrivateUsage]
        "client_id": "3f0c2c55-0000-4000-8000-000000000000", "client_name": "Teszt App",
        "scope": scopes})
    return env.get_template("consent.html").render(APP_NAME="WORF", nonce="n", **vars(ctx))


def test_consent_ctx_carries_the_same_scopes_grouped():
    ctx = authorize_route._consent_ctx("req-123", {  # pyright: ignore[reportPrivateUsage]
        "client_id": "x", "scope": SCOPES})

    assert ctx.scopes == SCOPES
    assert ctx.scope_groups == scope_catalog.group_scopes(SCOPES)


def test_scopes_render_as_collapsible_groups_with_counts_first_open():
    html = _render(SCOPES)

    details = re.findall(r"<details[^>]*>", html)
    assert len(details) == 4  # base, group, post, media
    assert "open" in details[0]
    assert all("open" not in d for d in details[1:])
    assert re.search(r"Bejegyzések</span>\s*<span class=\"scope-group__count\">"
                     r"<span data-scope-count>2</span>", html)


def test_each_scope_shows_hungarian_label_and_raw_id_as_secondary_text():
    html = _render(SCOPES)

    assert "Bejegyzés létrehozása" in html
    assert '<code class="scopes__token">post.create.global</code>' in html
    # ismeretlen scope: a nyers azonosító a címke, nincs duplikált token-sor
    assert '<span class="scopes__label">media.upload</span>' in html
    assert '<code class="scopes__token">media.upload</code>' not in html


def test_consent_card_is_an_accessible_dialog_with_search():
    html = _render(SCOPES)

    assert 'role="dialog"' in html
    assert 'aria-modal="true"' in html
    assert 'aria-labelledby="consentTitle"' in html and 'id="consentTitle"' in html
    assert 'id="scopeSearch"' in html and 'for="scopeSearch"' in html


def test_forms_still_post_only_request_id_and_action():
    html = _render(SCOPES)

    assert html.count('action="/oauth/authorize/consent"') == 2
    assert html.count('name="request_id" value="req-123"') == 2
    assert set(re.findall(r'name="([^"]+)"', html)) == {"request_id", "action", "description",
                                                       "viewport"}


def test_no_scopes_shows_basic_access_note_without_search():
    html = _render([])

    assert "Alap hozzáférés" in html
    assert 'id="scopeSearch"' not in html
    assert "<details" not in html
