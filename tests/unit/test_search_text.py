"""A kereső adatbázis nélküli része: szavakra bontás, ragok, kiemelés, szövegrészlet, csoportnév-illesztés."""
import uuid

import pytest

from conftest import _prepare_env

_prepare_env()

from services.search.access import GroupInfo  # noqa: E402
from services.search.engine import GROUP_ONLY_BOOST, MAX_GROUP_MATCHES, WEIGHT_GROUP, IsKeyLike, MatchGroups  # noqa: E402
from services.search.text import (  # noqa: E402
    MAX_TOKENS,
    Highlight,
    IsSearchable,
    MakeSnippet,
    ParseTokens,
    Shorten,
    Stem,
    TitleTokens,
)


def typed(tokens) -> list[str]:
    return [token.typed for token in tokens]


@pytest.mark.parametrize("word, stem", [
    ("feladatokat", "feladat"), ("feladatot", "feladat"), ("szerzodesben", "szerzodes"), ("projektek", "projekt"),
    ("jogosultsagoknak", "jogosultsag"), ("autok", "auto"), ("koltsegvetest", "koltsegvetes"),
    # Rövid vagy ragtalan szót nem csonkít meg.
    ("admin", "admin"), ("ember", "ember"), ("kep", "kep"), ("rekord", "rekord"), ("2026", "2026"),
])
def test_hungarian_endings_are_removed(word, stem):
    assert Stem(word) == stem


@pytest.mark.parametrize("word", ["feladatokat", "adminok", "szamlaval", "internet", "kabinet", "titok", "csoportban"])
def test_the_shortened_word_is_always_a_prefix_of_the_original(word):
    """Ezért a rövidítés sosem veszíthet el olyan találatot, amelyet az eredeti szó megtalálna."""
    assert word.startswith(Stem(word)) and len(Stem(word)) >= 4


def test_query_words():
    assert typed(ParseTokens("admin admin")) == ["admin", "admin"]
    assert typed(ParseTokens("az admin es a szerver")) == ["admin", "szerver"]
    assert typed(ParseTokens("az a")) == ["az", "a"]
    assert ParseTokens("") == []
    assert len(ParseTokens(" ".join(f"szo{index}" for index in range(50)))) == MAX_TOKENS


def test_a_single_letter_is_not_enough_to_search():
    assert not IsSearchable(ParseTokens("x"))
    assert not IsSearchable(ParseTokens(""))
    assert IsSearchable(ParseTokens("x ab"))


def test_similar_search_ignores_dates_and_version_marks():
    assert typed(TitleTokens("szerzodes kovacs 2026 v2")) == ["szerzodes", "kovacs"]
    assert typed(TitleTokens("2026 03 v2")) == ["2026", "03", "v2"]
    assert TitleTokens("a") == []


def test_highlights_follow_javascript_string_positions():
    tokens = ParseTokens("arvizturo admin")
    assert Highlight("Árvíztűrő ADMIN-felület", tokens) == [[0, 9], [10, 15]]
    # Az emoji a JavaScriptben két pozíció.
    assert Highlight("🙂 admin", tokens) == [[3, 8]]
    assert Highlight("uj_admin_lista", tokens) == [[3, 8]]
    assert Highlight("superadmin", tokens) == []
    assert Highlight("bármi", []) == []


def test_highlight_prefers_the_typed_word_over_its_shortened_form():
    assert Highlight("Feladatok és feladatlap", ParseTokens("feladatok")) == [[0, 9], [13, 20]]


def test_single_letter_words_highlight_only_whole_words():
    assert Highlight("B terv, belső", ParseTokens("b terv")) == [[0, 1], [2, 6]]


def test_snippet_shows_the_surroundings_of_the_match_as_plain_text():
    text = "bevezető szöveg " * 30 + "itt van a szerver &lt;b&gt; leírása " + "további szöveg " * 30

    snippet = MakeSnippet(text, ParseTokens("szerver"))

    assert snippet.startswith("…") and snippet.endswith("…") and len(snippet) <= 182
    assert "itt van a szerver <b> leírása" in snippet


def test_snippet_prefers_the_place_with_the_most_words():
    text = "admin " + "x " * 200 + "admin szerver jelszó " + "y " * 200

    assert "admin szerver jelszó" in MakeSnippet(text, ParseTokens("admin szerver jelszo"))


def test_snippet_edge_cases():
    assert MakeSnippet(None, ParseTokens("admin")) is None
    assert MakeSnippet(" \n ", ParseTokens("admin")) is None
    assert MakeSnippet("Rövid leírás", ParseTokens("admin")) == "Rövid leírás"
    assert len(MakeSnippet("a" * 5000, ParseTokens("admin"))) <= 182


def test_long_titles_are_shortened():
    assert Shorten("rövid") == "rövid"
    assert Shorten("a" * 400) == "a" * 300 + "…"


ADMIN, MARKETING = uuid.uuid4(), uuid.uuid4()
GROUPS = {
    ADMIN: GroupInfo(name="Admin", words=("admin",)),
    MARKETING: GroupInfo(name="Marketing csapat", words=("marketing", "csapat")),
}


@pytest.mark.parametrize("query, expected", [
    ("admin admin", {ADMIN: (["admin"], WEIGHT_GROUP)}),
    ("admin szerver", {ADMIN: (["szerver"], WEIGHT_GROUP)}),
    ("szerver admin", {ADMIN: (["szerver"], WEIGHT_GROUP)}),
    ("admin", {ADMIN: (["admin"], GROUP_ONLY_BOOST)}),
    ("marketing csapat riport", {MARKETING: (["riport"], WEIGHT_GROUP)}),
    ("riport", {}),
])
def test_group_names_use_up_the_matching_word(query, expected):
    matches = MatchGroups(ParseTokens(query), GROUPS)

    assert {group: (typed(match.tokens), match.boost) for group, match in matches.items()} == expected


def test_only_a_few_different_group_matches_are_kept():
    """A sok különböző maradék szókészlet lassú lekérdezést adna; az azonosak együtt maradnak."""
    query = ParseTokens("aa bb cc dd ee ff gg hh")
    groups = {uuid.uuid4(): GroupInfo(name=word, words=(word,)) for word in "aa bb cc dd ee ff gg hh".split()}
    same = {uuid.uuid4(): GroupInfo(name="aa", words=("aa",)) for _ in range(20)}

    assert len(MatchGroups(query, groups)) == MAX_GROUP_MATCHES
    assert len(MatchGroups(query, same)) == 20


@pytest.mark.parametrize("query, result", [
    ("ADM-12", True), (" adm-12 ", True), ("ÉRT-3", True), ("admin", False), ("2026-12", False), ("adm-12 hiba", False),
])
def test_issue_keys_are_recognised(query, result):
    assert IsKeyLike(query) is result
