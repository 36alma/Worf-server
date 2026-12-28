"""A keresőszöveg feldolgozása: szavakra bontás, ragok, kiemelés, szövegrészlet. Adatbázist nem használ.

A függvények MÁR normalizált (kisbetűs, ékezet és írásjel nélküli) szavakat várnak: ezt az adatbázis
`worf_search_norm` függvénye adja, így a keresett szó és az index biztosan ugyanúgy készül."""
import html
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

MAX_TOKENS = 8
MAX_TITLE_LENGTH = 300
SNIPPET_LENGTH = 180
SNIPPET_LEAD = 40
MAX_SNIPPET_MATCHES = 100

# Töltelékszavak: csak akkor számítanak, ha a keresésben nincs más szó.
STOP_WORDS = frozenset({"a", "az", "es", "egy", "is", "the", "of", "and"})

# Magyar végződések (ékezet nélkül) és az, hogy legalább hány betűnek kell maradnia előttük. A Postgres magyar
# szótövezője itt használhatatlan (az "admin" szót "adm"-re vágja), ezért csak a keresett szó végét rövidítjük. Az
# eredeti szó találatai ettől sosem vesznek el, mert a rövidített alak mindig az eredeti eleje.
_CASES = ("ban", "ben", "bol", "nak", "nek", "val", "vel", "rol", "tol", "hoz", "hez", "nal", "nel", "ert", "kent")
_SHORT_CASES = ("ra", "re", "ba", "be", "on", "en", "ot", "et")
_PLURALS = ("ok", "ek", "ak")
_ENDINGS: dict[str, int] = {
    **{ending: 4 for ending in (*_CASES, *_PLURALS, "aink", "eink")},
    **{ending: 5 for ending in (*_SHORT_CASES, "unk")},
    **{plural + case: 4 for plural in _PLURALS for case in (*_CASES, *_SHORT_CASES, "at", "kal", "kel")},
}
_ENDINGS_BY_LENGTH = sorted(_ENDINGS, key=len, reverse=True)
_VOWELS = "aeiou"


@dataclass(frozen=True)
class Token:
    """Egy keresett szó: ahogy beírták (`typed`), és a végződés nélküli eleje (`stem`), amellyel keresünk."""
    typed: str
    stem: str

    @property
    def is_prefix(self) -> bool:
        """Az egybetűs szó csak önálló szóként számít: szókezdetként szinte mindenre illene."""
        return len(self.typed) > 1


def Stem(word: str) -> str:
    """A szó eleje a felismert magyar végződés nélkül ("feladatokat" -> "feladat")."""
    for ending in _ENDINGS_BY_LENGTH:
        if word.endswith(ending) and len(word) - len(ending) >= _ENDINGS[ending]:
            return word[:-len(ending)]
    if len(word) >= 6 and word.endswith("t"):
        return word[:-1]
    if len(word) >= 5 and word.endswith("k") and word[-2] in _VOWELS:
        return word[:-1]
    return word


def ParseTokens(normalized: str) -> list[Token]:
    """A normalizált keresőszöveg szavai, legfeljebb `MAX_TOKENS`. Az ismétlés megmarad: az "admin admin" első
    szava lehet a csoport neve, a második a keresett kifejezés."""
    words = normalized.split()
    meaningful = [word for word in words if word not in STOP_WORDS] or words
    return [Token(typed=word, stem=Stem(word)) for word in meaningful[:MAX_TOKENS]]


def TitleTokens(normalized: str) -> list[Token]:
    """Egy meglévő cím jellemző szavai a hasonló elemek kereséséhez: számok, verziójelek ("v2") és rövid szavak
    nélkül. Ha így semmi sem marad ("2026_03.pdf"), a legalább kétbetűs szavak számítanak."""
    words = list(dict.fromkeys(normalized.split()))
    telling = [
        word for word in words
        if len(word) > 2 and word not in STOP_WORDS and not re.fullmatch(r"v?\d+", word)
    ] or [word for word in words if len(word) > 1]
    return [Token(typed=word, stem=Stem(word)) for word in telling[:MAX_TOKENS]]


def IsSearchable(tokens: Sequence[Token]) -> bool:
    """Legalább egy kétbetűs szó kell: egyetlen betűre szinte minden illene."""
    return any(token.is_prefix for token in tokens)


def _fold_table() -> dict[int, str]:
    """Karakterenként egy az egyhez helyettesítés (kisbetű, ékezet nélkül), hogy a pozíciók ne csússzanak el."""
    special = {"ø": "o", "đ": "d", "ð": "d", "ł": "l", "ß": "s", "æ": "a", "œ": "o", "ı": "i", "þ": "t"}
    table: dict[int, str] = {}
    for code in (*range(0x41, 0x530), *range(0x1E00, 0x2000)):
        lowered = chr(code).lower()
        base = unicodedata.normalize("NFD", special.get(lowered, lowered))[:1]
        if base and base != chr(code):
            table[code] = base
    return table


_FOLD = _fold_table()


def _pattern(tokens: Sequence[Token]) -> re.Pattern[str]:
    """A keresett szavak szókezdő előfordulásai. Az aláhúzás is szóhatár, ahogy az indexben."""
    prefixes = {variant for token in tokens if token.is_prefix for variant in (token.typed, token.stem)}
    variants = [re.escape(prefix) for prefix in sorted(prefixes, key=len, reverse=True)]
    variants += [re.escape(token.typed) + r"(?![^\W_])" for token in tokens if not token.is_prefix]
    return re.compile(r"(?<![^\W_])(?:" + "|".join(variants) + ")")


def _utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def Highlight(text: str, tokens: Sequence[Token]) -> list[list[int]]:
    """A kiemelendő részek [kezdet, vég) pozíciói. A JavaScript szövegindexelése szerint számol (UTF-16), ezért
    a frontend közvetlenül `text.slice(kezdet, vég)`-et hívhat, emojik mellett is."""
    if not tokens:
        return []
    return [
        [_utf16_length(text[:match.start()]), _utf16_length(text[:match.end()])]
        for match in _pattern(tokens).finditer(text.translate(_FOLD))
    ]


def Shorten(text: str, limit: int = MAX_TITLE_LENGTH) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _best_match(folded: str, tokens: Sequence[Token]) -> int:
    """Annak az egyezésnek a helye, ahonnan egy részletnyi szövegbe a legtöbb különböző keresett szó fér."""
    matches = list(_pattern(tokens).finditer(folded))[:MAX_SNIPPET_MATCHES] if tokens else []
    best, best_count = 0, 0
    for index, first in enumerate(matches):
        reach = first.start() + SNIPPET_LENGTH - SNIPPET_LEAD
        count = len({match.group() for match in matches[index:] if match.end() <= reach})
        if count > best_count:
            best, best_count = first.start(), count
    return best


def MakeSnippet(text: str | None, tokens: Sequence[Token]) -> str | None:
    """Rövid, sima szöveges részlet az első jó egyezés környékéről (egyezés nélkül a szöveg eleje). A bemenet már
    HTML-tagek nélküli; az entitásokat itt oldjuk fel, ezért a frontend csak szövegként jelenítheti meg."""
    clean = " ".join(html.unescape(text or "").split())
    if not clean:
        return None
    match_at = _best_match(clean.translate(_FOLD), tokens)
    start = max(0, match_at - SNIPPET_LEAD)
    if start > 0:
        space = clean.find(" ", start, match_at)
        start = space + 1 if space >= 0 else match_at
    end = start + SNIPPET_LENGTH
    if end < len(clean):
        space = clean.rfind(" ", start + SNIPPET_LENGTH // 2, end)
        end = space if space >= 0 else end
    return ("…" if start > 0 else "") + clean[start:end] + ("…" if end < len(clean) else "")
