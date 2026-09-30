"""Az inbox-elem címe és szövege az értesítés push-sablonjából (`{title, body}` JSON, Jinja).

A kimenet egyszerű szöveg (plain text): a frontendnek szövegként kell megjelenítenie, sosem HTML-ként, mert a
sablonváltozók felhasználói tartalmat (eseménynév, task-cím, ...) hordoznak."""
import json
from pathlib import Path

from jinja2 import Environment, StrictUndefined, select_autoescape

from conf.notifiers.structures.base import BaseNotifier

TITLE_MAX_LENGTH = 200
BODY_MAX_LENGTH = 1000

# Plain text kimenet: HTML-escape nélkül renderelünk (a tárolt és kiadott érték szöveg, nem markup).
_env = Environment(
    undefined=StrictUndefined,
    autoescape=select_autoescape(enabled_extensions=(), default_for_string=False, default=False),
)


def _clean(value: str, limit: int) -> str:
    # A NUL és egyéb vezérlőkarakterek (a sortörés kivételével) kimaradnak; Postgres TEXT nem tárol NUL-t.
    cleaned = "".join(ch for ch in value if ch == "\n" or ch >= " ").strip()
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def RenderInboxContent(message_obj: BaseNotifier) -> tuple[str, str]:
    root, filename = message_obj.push_template_root, message_obj.push_template_file
    fallback_title = message_obj.mail_subject or message_obj.description or message_obj.Type
    if root is None or filename is None:
        return _clean(fallback_title, TITLE_MAX_LENGTH), ""
    template = json.loads((Path.cwd() / root / filename).read_text(encoding="utf-8"))
    title = _env.from_string(str(template.get("title") or fallback_title)).render(**message_obj.data)
    body = _env.from_string(str(template.get("body") or "")).render(**message_obj.data)
    return _clean(title, TITLE_MAX_LENGTH), _clean(body, BODY_MAX_LENGTH)
