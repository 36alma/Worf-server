import html as html_lib
from typing import Final

import nh3

from services.palette.catalog import REFERENCE_TYPES

# A napirendi pont content_html mezőjének engedélyezett HTML-alakja: alap
# formázás + a rich text szerkesztő @mention/`/`parancs chipjeihez szükséges
# span[data-mention-*]/span[data-command-*] attribútum-kombinációk. Az attribútum
# lista csak a NEVEKET engedélyezi - a `data-command-type` ÉRTÉKÉT az
# `_attribute_filter` szűri a palette katalógus hivatkozható típusaira; a
# data-mention-id/data-command-id tényleges tartalmát az extraction oldal
# (mentions.py / services/palette/references.py) ellenőrzi az opaque id
# dekódolással.
_ALLOWED_TAGS: Final[set[str]] = {
    "p", "br", "strong", "em", "u", "ul", "ol", "li", "a", "span",
}
_ALLOWED_ATTRIBUTES: Final[dict[str, set[str]]] = {
    "a": {"href"},
    "span": {
        "data-mention-type", "data-mention-id",
        "data-command-type", "data-command-id",
    },
}
_ALLOWED_URL_SCHEMES: Final[set[str]] = {"http", "https"}


def _attribute_filter(tag: str, attr: str, value: str) -> str | None:
    # Csak a `/` parancs-katalógusban szereplő entitástípusokra hivatkozó chip
    # maradhat meg (task/event/post/file) - bármi más típus (pl. régi MCP-eszköznév)
    # attribútuma eldobódik, a chip így nem hivatkozásként értelmeződik.
    if attr == "data-command-type" and value not in REFERENCE_TYPES:
        return None
    return value


def SanitizeRichTextHtml(html: str | None) -> str | None:
    """Szerver-oldali HTML-szanitizálás a jegyzőkönyv napirendi pont rich text
    (`content_html`) mezőjéhez.

    Mindig lefut, függetlenül attól, hogy a frontend állítása szerint már
    szanitizált a bemenet - sosem bízunk a kliensoldali tisztításban (XSS
    védelmi mélységi elv).
    """
    if html is None:
        return None
    return nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes=_ALLOWED_URL_SCHEMES,
        link_rel=None,
        attribute_filter=_attribute_filter,
    )


def PlainTextToRichTextHtml(text: str | None) -> str | None:
    """Sima szöveget (pl. AI-alapú jegyzőkönyv-importból) minimál HTML-lé alakít:
    entitás-escape + bekezdésenkénti `<p>` csomagolás, hogy a tartalom
    konzisztens legyen a kézzel szerkesztett (immár HTML-t tároló) napirendi
    pontokkal.
    """
    if text is None:
        return None
    stripped = text.strip()
    if not stripped:
        return None
    paragraphs = [p.strip() for p in stripped.replace("\r\n", "\n").split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [stripped]
    return "".join(
        "<p>" + html_lib.escape(paragraph).replace("\n", "<br>") + "</p>"
        for paragraph in paragraphs
    )
