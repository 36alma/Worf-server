"""A kereső valódi Postgresen: jogosultság, rangsor, elírás-tűrés, hasonló elemek, végpontok.

A jogosultsági tesztek minden típusnál azt ellenőrzik, hogy a nem látható tartalom sem a találatok, sem a darabszámok
között nem jelenik meg."""
import datetime
import importlib
import random
import uuid

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from search_world import (
    ALL_GROUP_PERMISSIONS,
    COMMENT_READ,
    MINUTES_READ,
    POST_READ,
    TASK_READ,
    SearchWorld,
    now,
)

from core import config
from db.session import SessionLocal
from models import Files, Folders, MeetingMinutes, MeetingMinutesStatus, post_model, task_model
from models.post.post_status import PostStatus
from services.files import access_control
from services.files.access_control import Capability
from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.post import post as post_service
from services.post.utils.get.post_id_cover import PostIDCover
from services.search import KINDS, FindSimilar, SearchAll, SearchCaller, SearchFilters, service, sources
from services.task.utils.get.cover import TaskIDCorver

pytestmark = pytest.mark.integration

IP = "127.0.0.1"
DAY = datetime.timedelta(days=1)


@pytest.fixture(scope="module")
def world():
    search_world = SearchWorld()
    yield search_world
    search_world.dispose()


@pytest.fixture(autouse=True)
def _storage(monkeypatch):
    monkeypatch.setattr(config, "STORAGE_PROVIDER", "minio")


def decode(item) -> uuid.UUID:
    decoders = {
        "task": TaskIDCorver().decode, "minutes": MeetingMinutesIDCorver().decode, "file": FileID().decode,
        "group": GroupID().decode, "post": lambda value: PostIDCover().decode(ip=IP, post_id_encrypted=value)}
    return decoders[item["type"]](item["id"])


def search(user_id, query, *kinds, scopes=None, limit=50, offset=0, **filters):
    return SearchAll(
        ip=IP, caller=SearchCaller(user_id=user_id, scopes=scopes), query=query, limit=limit, offset=offset,
        filters=SearchFilters(kinds=frozenset(kinds or KINDS), **filters))


def found(result) -> set[uuid.UUID]:
    ids = {decode(item) for item in result["results"]}
    assert result["total"] == len(ids) == sum(result["counts"].values())
    return ids


def titles(result) -> list[str]:
    return [item["title"] for item in result["results"]]


# --- Jogosultság ---

def test_every_group_type_needs_its_own_permission(world):
    me, author = world.user(), world.user()
    contents = {}
    for name, permissions in {
        "minden": ALL_GROUP_PERMISSIONS, "feladat": (TASK_READ,), "komment nélkül": (TASK_READ, POST_READ),
        "csak komment": (COMMENT_READ,), "poszt": (POST_READ,), "jegyzőkönyv": (MINUTES_READ,), "tag": (), "idegen": None,
    }.items():
        group = world.group(f"Kör {name}")
        if permissions is not None:
            world.join(group, me, permissions)
        world.join(group, author)
        plain = world.task(group, "Sima feladat")
        world.comment(plain, "zebrakód a kommentben", author)
        minutes = world.minutes(group, "Heti egyeztetés")
        world.agenda(minutes, "Zebrakód bevezetése")
        contents[name] = {
            "task": world.task(group, "Zebrakód feladat"), "comment": plain, "agenda": minutes,
            "post": world.post("Zebrakód poszt", author, group), "minutes": world.minutes(group, "Zebrakód jegyzőkönyv")}

    result = search(me, "zebrakód", "task", "post", "minutes")

    expected = (
        [contents["minden"][part] for part in ("task", "comment", "agenda", "post", "minutes")]
        + [contents[name]["task"] for name in ("feladat", "komment nélkül")]
        + [contents[name]["post"] for name in ("komment nélkül", "poszt")]
        + [contents["jegyzőkönyv"][part] for part in ("agenda", "minutes")])
    assert found(result) == set(expected)
    assert result["counts"] == {"task": 4, "post": 3, "minutes": 4}


def test_permission_loss_is_effective_immediately(world):
    me = world.user()
    group = world.group("Távozó")
    world.join(group, me)
    task = world.task(group, "Ibolyaszín kampány")
    assert found(search(me, "ibolyaszín", "task")) == {task}

    world.execute("DELETE FROM group_members WHERE user_id = :me", me=me)

    assert search(me, "ibolyaszín")["total"] == 0


def test_unpublished_posts_belong_to_their_author(world):
    me, author = world.user(), world.user()
    group = world.group("Szerkesztőség")
    world.join(group, me)
    world.join(group, author)
    visible = {
        world.post("Mandula hír", author, group), world.post("Mandula közlemény", author, group, expires_at=now() + DAY),
        world.post("Mandula saját vázlat", me, group, status="draft"),
        world.post("Mandula globális hír", author),
    }
    for status in ("draft", "pending_review", "scheduled", "archived"):
        world.post(f"Mandula idegen {status}", author, group, status=status)
        world.post(f"Mandula idegen globális {status}", author, status=status)
    world.post("Mandula lejárt", author, group, expires_at=now() - DAY)
    world.post("Mandula törölt", author, group, deleted_at=now())
    own_archived = world.post("Mandula saját archivált", me, group, status="archived")

    assert found(search(me, "mandula", "post")) == visible
    assert found(search(me, "mandula", "post", include_archived=True)) == visible | {own_archived}


def test_author_only_statuses_match_the_post_service():
    assert set(sources.AUTHOR_ONLY_STATUSES) == set(post_service._AUTHOR_ONLY_STATUSES)


def test_global_posts_and_own_groups_need_global_permissions(world):
    member, limited = world.user(), world.user(permissions=())
    group = world.group("Jázminkert")
    for user in (member, limited):
        world.join(group, user)
    post = world.post("Jázminkert megnyitó", member)

    assert found(search(member, "jázminkert")) == {group, post}
    assert search(limited, "jázminkert")["total"] == 0


def test_trashed_archived_and_replaced_items_are_hidden(world):
    me = world.user()
    group = world.group("Irattár")
    world.join(group, me)
    alive = {world.task(group, "Lepkefa feladat"), world.minutes(group, "Lepkefa ülés")}
    archived = {
        world.task(group, "Lepkefa régi feladat", is_archived=True),
        world.minutes(group, "Lepkefa archivált ülés", archived_at=now()),
        world.minutes(group, "Lepkefa leváltott ülés", status=MeetingMinutesStatus.ARCHIVED)}
    world.minutes(group, "Lepkefa törölt ülés", deleted_at=now())
    world.file(me, "lepkefa_torolt.pdf", deleted_at=datetime.datetime.now())

    assert found(search(me, "lepkefa")) == alive
    assert found(search(me, "lepkefa", include_archived=True)) == alive | archived


def test_other_groups_are_never_named(world):
    """A más csoportjából megosztott fájl látszik, de sem a csoport, sem a mappa neve nem szivároghat ki."""
    me, owner = world.user(), world.user()
    secret = world.group("Titkos Projekt")
    world.join(secret, owner)
    folder = world.folder(owner, "Felvásárlás", group_id=secret)
    file = world.file(owner, "gesztenye_terv.pdf", group_id=secret, folder_id=folder)
    world.share_file(file, owner, user_id=me)

    result = search(me, "gesztenye")

    assert found(result) == {file}
    assert result["results"][0]["group"] is None and result["results"][0]["extra"]["folder"] is None
    assert "Titkos" not in str(result) and "Felvásárlás" not in str(result)
    assert search(me, "titkos projekt")["total"] == 0
    owned = search(owner, "gesztenye")["results"][0]
    assert owned["group"]["name"] == "Titkos Projekt" and owned["extra"]["folder"]["name"] == "Felvásárlás"


def _random_file_tree(world, users, groups, rng):
    """Véletlenszerű mappafa és fájlok mindenféle megosztással (lejárt és VIEW nélküli is)."""
    def flags():
        expiry = rng.choice([None, None, datetime.datetime.now() + DAY, datetime.datetime.now() - DAY])
        return {"can_view": rng.random() < 0.7, "expiration_date": expiry}

    folders, files = [], []
    for index in range(70):
        parent = rng.choice(folders) if folders and rng.random() < 0.7 else None
        folders.append(world.folder(
            rng.choice(users), f"mappa {index}", group_id=rng.choice(groups) if rng.random() < 0.15 else None, parent=parent))
    for index in range(160):
        files.append(world.file(
            rng.choice(users), f"okaliptusz {index}.pdf", group_id=rng.choice(groups) if rng.random() < 0.2 else None,
            folder_id=rng.choice(folders) if rng.random() < 0.7 else None))
    for item, share in ((folder, world.share_folder) for folder in rng.sample(folders, 25)):
        share(item, users[0], user_id=rng.choice(users), group_id=rng.choice(groups), **flags())
    for item, share in ((file, world.share_file) for file in rng.sample(files, 50)):
        share(item, users[0], user_id=rng.choice(users), group_id=rng.choice(groups), **flags())
    return folders, files


def test_file_visibility_equals_the_object_level_access_rules(world):
    """A kereső lekérdezésbe épített szabálya pontosan ugyanazt engedi, mint a fájlműveletek jogkör-számítása."""
    rng = random.Random(20261223)
    users = [world.user() for _ in range(5)]
    groups = [world.group(f"Fájlkör {index}") for index in range(4)]
    for group in groups:
        for user in rng.sample(users, 2):
            world.join(group, user)
    _random_file_tree(world, users, groups, rng)
    sizes = []
    for user in users:
        with SessionLocal() as session:
            files, folders = session.query(Files).all(), session.query(Folders).all()
            may_view = {
                file.id for file in files
                if Capability.VIEW in access_control.file_effective_capabilities(session, file, user)}
            may_open = {
                folder.id for folder in folders
                if Capability.VIEW in access_control.folder_effective_capabilities(session, folder, user)}
            in_query = set(session.scalars(select(Files.id).where(access_control.viewable_file_condition(user))))
            folders_in_query = set(session.scalars(access_control.viewable_folder_ids(user)))
            trees = {file.id for file in files if file.original_name.startswith("okaliptusz")}
        assert in_query == may_view and folders_in_query == may_open
        result = search(user, "okaliptusz", "file")
        assert result["total"] == len(may_view & trees)
        assert {decode(item) for item in result["results"]} <= may_view & trees
        sizes.append(len(may_view & trees))
    assert 0 < min(sizes) and max(sizes) < 160, sizes


def _random_contents(world, users, groups, rng) -> int:
    """Típusonként ennyi elem, véletlen szerzővel, állapottal, lejárattal, kukával; mindnek egyedi a címe."""
    amount = 120
    chance = lambda share: rng.random() < share  # noqa: E731
    world.add_all([post_model.Post(
        title=f"Borostyán poszt {index}", content="-", author_id=rng.choice(users), group_id=rng.choice([*groups, None]),
        is_global=chance(0.25), status=rng.choice([status.value for status in PostStatus] + ["published"] * 3),
        expires_at=rng.choice([None, None, now() + DAY, now() - DAY]), deleted_at=now() if chance(0.15) else None)
        for index in range(amount)])
    world.add_all([task_model.Task(
        issue_key=f"B{uuid.uuid4().hex[:12]}", summary=f"Borostyán feladat {index}", group_id=rng.choice(groups),
        is_archived=chance(0.25)) for index in range(amount)])
    world.add_all([MeetingMinutes(
        subject=f"Borostyán ülés {index}", group_id=rng.choice(groups), meeting_date=now(),
        status=rng.choice(list(MeetingMinutesStatus)), archived_at=now() if chance(0.25) else None,
        deleted_at=now() if chance(0.15) else None) for index in range(amount)])
    return amount


def test_search_finds_exactly_what_the_list_endpoints_show(world):
    """Véletlen jogokkal és állapotokkal, valódi tokennel: a kereső köre megegyezik a meglévő listázó végpontokéval.
    Ha egy listázó szabálya változik, ez a teszt jelzi, hogy a `services/search/sources.py` is módosítandó."""
    rng = random.Random(1223)
    application = FastAPI()
    for name in ("group_route", "global", "task_route", "minutes_route"):
        application.include_router(importlib.import_module(f"api.v1.{name}").app)
    endpoints = TestClient(application)
    users = [world.user(("post.get.global",) if index % 2 else ()) for index in range(4)]
    groups = [world.group(f"Végpontkör {index}") for index in range(3)]
    for group in groups:
        for user in rng.sample(users, 3):
            world.join(group, user, tuple(name for name in ALL_GROUP_PERMISSIONS if rng.random() < 0.6))
    amount = _random_contents(world, users, groups, rng)
    seen = {"post": 0, "task": 0, "minutes": 0}

    for user in users:
        token = world.token(user)

        def listed(path, rows, title, *group, **body) -> set[str]:
            answer = endpoints.post(path, json={
                "Bearer": token, **({"group_id": GroupID().encode(group[0])} if group else {}), **body})
            assert answer.status_code in (200, 403, 404), answer.text  # 403: nincs joga, 404: üres lista
            names = {row.get("post", row)[title] for row in answer.json()[rows]} if answer.status_code == 200 else set()
            return {name for name in names if name.startswith("Borostyán")}  # a többi teszt globális posztjai nélkül

        def everywhere(path, rows, title, **body) -> set[str]:
            return set().union(*(listed(path, rows, title, group, **body) for group in groups))

        posts = {"load_post_number": 100}
        panel = everywhere("/v1/group/post/panel", "posts", "title", **posts) | listed(
            "/v1/global/post/panel", "posts", "title", **posts)
        own_archived = everywhere("/v1/group/post/panel", "posts", "title", status="archived", **posts) | listed(
            "/v1/global/post/panel", "posts", "title", status="archived", **posts)
        tasks, all_tasks = (everywhere(
            "/v1/task/panel", "tasks", "summary", page_number=1, load_task_number=100, include_archived=archived)
            for archived in (False, True))
        minutes = everywhere("/v1/minutes/list", "minutes", "subject", load_number=100, archived=None)

        for kind, usual, everything in (
                ("post", panel, panel | own_archived), ("task", tasks, all_tasks), ("minutes", None, minutes)):
            found_all = titles(search(user, "borostyán", kind, limit=1000, include_archived=True))
            assert set(found_all) == everything and len(found_all) == len(everything), kind
            found_usual = set(titles(search(user, "borostyán", kind, limit=1000)))
            assert found_usual <= everything if usual is None else found_usual == usual, kind
            seen[kind] += len(everything)
    # Van mit összevetni: minden típusból látszik valami, de nem mindenkinek minden.
    assert all(0 < number < amount * len(users) for number in seen.values()), seen


def test_folder_inheritance_stops_at_the_same_depth(world):
    owner, guest = world.user(), world.user()
    chain = [world.folder(owner, "szint 0")]
    for level in range(1, access_control.MAX_FOLDER_DEPTH + 3):
        chain.append(world.folder(owner, f"szint {level}", parent=chain[-1]))
    world.share_folder(chain[0], owner, user_id=guest, can_view=True)
    with SessionLocal() as session:
        expected = {
            folder.id for folder in session.query(Folders).filter(Folders.id.in_(chain))
            if Capability.VIEW in access_control.folder_effective_capabilities(session, folder, guest)}
        actual = set(session.scalars(access_control.viewable_folder_ids(guest)))
    assert actual == expected and 0 < len(expected) < len(chain)


@pytest.mark.parametrize("scopes, kinds", [
    (frozenset({TASK_READ}), {"task"}),
    (frozenset({COMMENT_READ}), set()),
    (frozenset({"files.read"}), {"file"}),
    (frozenset({POST_READ}), {"post"}),
    (frozenset({MINUTES_READ, "group.get.user"}), {"minutes", "group"}),
    (frozenset(), set()),
    (None, {"task", "post", "minutes", "file", "group"}),
])
def test_oauth_client_only_searches_within_its_scopes(world, scopes, kinds):
    me = world.user()
    group = world.group("Rozmaring")
    world.join(group, me)
    world.task(group, "Rozmaring feladat")
    world.comment(world.task(group, "Másik feladat"), "rozmaring komment")
    world.post("Rozmaring poszt", me, group)
    world.minutes(group, "Rozmaring ülés")
    world.file(me, "rozmaring.pdf")

    result = search(me, "rozmaring", scopes=scopes)

    assert set(result["counts"]) == kinds
    assert result["counts"].get("task", 0) == (2 if scopes is None else int(TASK_READ in scopes))


def test_minutes_and_files_need_configured_storage(world, monkeypatch):
    me = world.user()
    group = world.group("Raktár")
    world.join(group, me)
    task = world.task(group, "Kakukkfű leltár")
    world.minutes(group, "Kakukkfű ülés")
    world.file(me, "kakukkfu.pdf")
    monkeypatch.setattr(config, "STORAGE_PROVIDER", "none")

    assert found(search(me, "kakukkfű")) == {task}


# --- Rangsor és szövegkezelés ---

def test_group_name_plus_keyword_brings_that_group_first(world):
    """A megrendelői példa: "admin admin" -> az Admin csoport "admin" elemei elöl, utánuk minden más "admin"."""
    me = world.user()
    admin, marketing = world.group("Admin"), world.group("Marketing")
    for group in (admin, marketing):
        world.join(group, me)
    task = world.task(admin, "Admin jogosultságok felülvizsgálata", issue_key="ADM-1", description="<p>Negyedéves ellenőrzés</p>")
    file = world.file(me, "2026_admin-jelszo_szabalyzat.pdf", group_id=admin)
    elsewhere = world.task(marketing, "Admin hozzáférés kérése", issue_key="MKT-7")
    world.task(admin, "Szabadságok kiírása", issue_key="ADM-2")

    result = search(me, "admin admin")

    assert found(result) == {task, file, elsewhere, admin}
    assert {decode(item) for item in result["results"][:2]} == {task, file}
    first = next(item for item in result["results"] if item["type"] == "task")
    assert first["title"][slice(*first["highlights"]["title"][0])] == "Admin"
    assert first["snippet"] == "Negyedéves ellenőrzés" and first["matched_in"] == "title"
    assert first["group"]["name"] == "Admin" and first["extra"]["issue_key"] == "ADM-1"
    scores = [item["score"] for item in result["results"]]
    assert scores == sorted(scores, reverse=True) and all(0 < score <= 1 for score in scores)


def test_keyword_inside_the_named_group(world):
    me = world.user()
    sales, support = world.group("Értékesítés"), world.group("Ügyfélszolgálat")
    for group in (sales, support):
        world.join(group, me)
    inside = world.task(sales, "Negyedéves riport")
    both_words = world.task(support, "Értékesítés és riport egyeztetése")
    world.task(support, "Negyedéves riport")

    result = search(me, "értékesítés riport", "task")

    assert found(result) == {inside, both_words}


@pytest.mark.parametrize("query, exact", [
    ("koltsegvetes", True), ("KÖLTSÉGVETÉS", True), ("költségvetéseket", True), ("költség", True),
    ("költségvetés tervezése", True), ("tervezet", True), ("vetés", False), ("költségvetés hiányzószó", False),
])
def test_accents_case_and_endings(world, query, exact):
    """Pontos egyezés a szó elejére, ékezettől, betűmérettől és ragtól függetlenül. Szó belsejére csak az
    elírás-tűrő keresés illeszkedhet, ezt a `fuzzy` jelzi."""
    me = world.user()
    group = world.group("Pénzügy")
    world.join(group, me)
    task = world.task(group, "Költségvetés tervezése")

    result = search(me, query, "task")

    assert (found(result) == {task} and not result["fuzzy"]) is exact
    assert exact or result["fuzzy"] or result["total"] == 0


def test_typing_mistakes_fall_back_to_similar_titles(world):
    me = world.user()
    group = world.group("Elgépelés")
    world.join(group, me)
    typo = world.task(group, "Feladat kiosztása")

    result = search(me, "feldat", "task")
    exact = search(me, "feladat", "task")

    assert found(result) == {typo} and result["fuzzy"] is True
    assert found(exact) == {typo} and exact["fuzzy"] is False
    assert result["results"][0]["score"] < exact["results"][0]["score"]


def test_exact_and_similar_results_are_paged_as_one_list(world):
    me = world.user()
    group = world.group("Lapozás")
    world.join(group, me)
    exact = {world.task(group, "Szerveer beállítás"), world.comment(world.task(group, "Egyéb"), "szerveer") and None}
    for index in range(4):
        world.task(group, f"Szerver {index}")

    whole = search(me, "szerveer", "task")
    pages = [search(me, "szerveer", "task", limit=2, offset=offset) for offset in range(0, 8, 2)]

    assert whole["fuzzy"] is True and whole["total"] == 6
    assert decode(whole["results"][0]) in exact
    assert [decode(item) for page in pages for item in page["results"]] == [decode(item) for item in whole["results"]]
    assert all(page["total"] == 6 and page["counts"] == whole["counts"] for page in pages)


def test_paging_is_stable_and_complete(world):
    me = world.user()
    group = world.group("Oldalak")
    world.join(group, me)
    expected = {world.task(group, "Azonos cím palackposta") for _ in range(23)}

    pages = [search(me, "palackposta", limit=5, offset=offset) for offset in range(0, 30, 5)]

    ids = [decode(item) for page in pages for item in page["results"]]
    assert len(ids) == len(set(ids)) == 23 and set(ids) == expected
    assert [page["total"] for page in pages] == [23] * 6 and pages[-1]["results"] == []


def test_issue_key_comes_first(world):
    me = world.user()
    group = world.group("Projektek")
    world.join(group, me)
    wanted = world.task(group, "Bejelentkezés javítása", issue_key="PRJ-12")
    world.task(group, "PRJ 12 utómunkái: PRJ 12 lezárása", issue_key="PRJ-120")

    for query in ("PRJ-12", "prj-12", " prj-12 "):
        result = search(me, query, "task")
        assert decode(result["results"][0]) == wanted and result["results"][0]["score"] == 1.0


def test_comment_and_agenda_matches_appear_at_their_parent(world):
    me = world.user()
    group = world.group("Összevonás")
    world.join(group, me)
    task = world.task(group, "Rendszerfrissítés", description="Semmi különös.")
    for text in ("Előzmény. A menyétes hiba <b>újra</b> előjött &amp; javítandó.", "menyét", "menyétek"):
        world.comment(task, text, me)
    minutes = world.minutes(group, "Heti értekezlet")
    world.agenda(minutes, "Menyét ügy", "<p>Megbeszéltük.</p>")

    result = search(me, "menyét")

    assert found(result) == {task, minutes} and result["counts"] == {"task": 1, "minutes": 1}
    by_type = {item["type"]: item for item in result["results"]}
    assert by_type["task"]["matched_in"] == "comment" and by_type["minutes"]["matched_in"] == "agenda"
    assert "menyét" in by_type["task"]["snippet"] and "<b>" not in by_type["task"]["snippet"]
    assert by_type["minutes"]["snippet"] == "Menyét ügy – Megbeszéltük."


def test_filters(world):
    me, other = world.user(), world.user()
    first, second, foreign = world.group("Szűrő egy"), world.group("Szűrő kettő"), world.group("Szűrő idegen")
    for group in (first, second):
        world.join(group, me)
    old = world.task(first, "Szamóca régi", updated_at=now() - 30 * DAY, assignee_id=other)
    mine = world.task(first, "Szamóca saját", assignee_id=me)
    commented = world.task(second, "Más feladat")
    world.comment(commented, "szamóca", me)
    file = world.file(me, "szamoca.pdf")
    world.task(foreign, "Szamóca idegen")

    assert found(search(me, "szamóca")) == {old, mine, commented, file}
    assert found(search(me, "szamóca", "file")) == {file}
    assert found(search(me, "szamóca", group_ids=frozenset({first}))) == {old, mine}
    assert found(search(me, "szamóca", group_ids=frozenset({foreign}))) == set()
    assert found(search(me, "szamóca", mine=True)) == {mine, commented, file}
    assert found(search(me, "szamóca", date_to=now() - DAY)) == {old}
    assert found(search(me, "szamóca", "task", date_from=now() - DAY)) == {mine, commented}


def test_group_filter_covers_files_shared_with_the_group(world):
    """Ugyanaz a kör, mint a csoport fájllistája: a saját és a csoporttal megosztott fájlok."""
    me, owner = world.user(), world.user()
    mine, foreign = world.group("Bodza kör"), world.group("Idegen kör")
    world.join(mine, me)
    world.join(foreign, owner)
    own, shared = world.file(owner, "kamilla_1.pdf", group_id=mine), world.file(owner, "kamilla_2.pdf")
    world.share_file(shared, owner, group_id=mine)
    expired = world.file(owner, "kamilla_3.pdf")
    world.share_file(expired, owner, group_id=mine, expiration_date=datetime.datetime.now() - DAY)
    direct = world.file(owner, "kamilla_4.pdf", group_id=foreign)
    world.share_file(direct, owner, user_id=me)

    assert found(search(me, "kamilla")) == {own, shared, direct}
    assert found(search(me, "kamilla", group_ids=frozenset({mine}))) == {own, shared}
    by_group_name = search(me, "bodza kamilla", "file")
    assert {decode(item) for item in by_group_name["results"][:2]} == {own, shared}
    # A más körből megosztott fájl csak az elírás-tűrő rész végén, kisebb ponttal jöhet.
    assert by_group_name["fuzzy"] is True and by_group_name["results"][2]["score"] < by_group_name["results"][1]["score"]


def test_filtering_by_a_foreign_group_reveals_nothing(world):
    """A megosztott fájl és a globális poszt látszik, de az nem derülhet ki, melyik idegen csoporthoz tartozik."""
    me, owner = world.user(), world.user()
    foreign = world.group("Rejtett kör")
    world.join(foreign, owner)
    file = world.file(owner, "levendula.pdf", group_id=foreign)
    world.share_file(file, owner, user_id=me)
    post = world.post("Levendula globális", owner, foreign, is_global=True)

    assert found(search(me, "levendula")) == {file, post}
    assert search(me, "levendula", group_ids=frozenset({foreign}))["total"] == 0
    assert found(search(owner, "levendula", group_ids=frozenset({foreign}))) == {file, post}


@pytest.mark.parametrize("query", [
    "'; DROP TABLE task; --", "100%", "a_b", "\\", "admin:*", "!(a | b) & c <-> d", "🙂🙂", "  ", "a", "%%%", "x" * 200,
    "a b c d e f g h i j k l", "nul\u0000karakter", "1e5x 0x1f 10.5 2026-12-23", "ß œ № ½ ﷺ 漢字",
])
def test_any_query_text_is_safe(world, query):
    me = world.user()
    world.join(world.group("Biztonság"), me)

    result = search(me, query)

    assert result["total"] == len(result["results"])


def test_wildcards_in_the_query_are_plain_characters(world):
    me = world.user()
    group = world.group("Jelek")
    world.join(group, me)
    world.task(group, "Akvárium takarítása")

    for query in ("ak%um", "akv_rium", "akv*"):
        result = search(me, query, "task")
        assert result["total"] == 0 or result["fuzzy"] is (query != "akv*")


# --- Mentés: a keresőoszlop sosem akadályozhatja ---

def test_huge_texts_can_be_saved_and_searched(world):
    me = world.user()
    group = world.group("Hosszú")
    world.join(group, me)
    words = " ".join(f"szo{index}" for index in range(400_000))
    image = "<img src=\"data:image/png;base64," + "iVBORw0KGgo" * 500_000 + "\">"
    long_post = world.post("Pisztrángos " + words[:600_000], me, group, content=words)
    picture = world.post("Képes poszt", me, group, content=f"<p>eleje</p>{image}<p>utószóként pisztráng</p>")
    tags = world.task(group, "Pisztráng tagek", description="<a" * 1_000_000)

    result = search(me, "pisztráng")

    assert found(result) == {long_post, picture, tags}
    assert all(len(item["title"]) <= 301 and len(item["snippet"] or "") <= 182 for item in result["results"])


def test_index_follows_every_change(world):
    me = world.user()
    group = world.group("Követés")
    world.join(group, me)
    task = world.task(group, "Vadkacsa megfigyelés")

    world.execute("UPDATE task SET summary = 'Nádirigó megfigyelés' WHERE id = :id", id=task)

    assert search(me, "vadkacsa", "task")["total"] == 0
    assert found(search(me, "nádirigó", "task")) == {task}


# --- Hasonló elemek ---

def similar(user_id, kind, item_id, **options):
    return FindSimilar(ip=IP, caller=SearchCaller(user_id=user_id), kind=kind, item_id=item_id, **options)


def test_similar_files_by_name(world):
    me, owner = world.user(), world.user()
    group = world.group("Ügyvitel")
    world.join(group, me)
    source = world.file(me, "Szerzodes_Kovacs_2026_v2.pdf")
    versions = {world.file(me, "Szerzodes_Kovacs_2026_v1.pdf"), world.file(me, "szerzodes kovacs 2026.docx")}
    related = world.file(me, "Kovacs arajanlat.pdf")
    world.file(me, "Nyari menetrend.pdf")
    world.file(owner, "Szerzodes_Kovacs_2026_v3.pdf")
    trashed = world.file(me, "Szerzodes_Kovacs_2026_v0.pdf", deleted_at=datetime.datetime.now())
    task = world.task(group, "Kovács szerződés aláírása")

    result = similar(me, "file", source)

    assert found(result) == versions | {related}
    assert {decode(item) for item in result["results"][:2]} == versions
    assert found(similar(me, "file", source, kinds=["task"])) == {task}
    with pytest.raises(HTTPException) as missing:
        similar(me, "file", trashed)
    assert missing.value.status_code == 404


def test_similar_needs_a_visible_origin(world):
    """Az idegen elem és a nem létező elem válasza nem különböztethető meg."""
    me, owner = world.user(), world.user()
    group = world.group("Zárt kör")
    world.join(group, owner)
    hidden = {
        "task": world.task(group, "Bizalmas átszervezés"), "file": world.file(owner, "bizalmas atszervezes.pdf"),
        "post": world.post("Bizalmas átszervezés", owner, group), "minutes": world.minutes(group, "Bizalmas átszervezés"),
        "group": group}
    world.file(me, "atszervezes jegyzet.pdf")
    for kind, item_id in hidden.items():
        answers = []
        for candidate in (item_id, uuid.uuid4()):
            with pytest.raises(HTTPException) as error:
                similar(me, kind, candidate)
            answers.append((error.value.status_code, error.value.detail))
        assert answers[0] == answers[1] and answers[0][0] == 404


def test_similar_files_prefer_the_same_folder_only_if_it_is_visible(world):
    """Az azonos mappa kis előnyt ad, de aki a mappát nem láthatja, a pontszámból sem következtethet rá."""
    owner, guest = world.user(), world.user()
    folder = world.folder(owner, "Közös mappa")
    source = world.file(owner, "Berletszerzodes minta.pdf", folder_id=folder)
    beside, elsewhere = world.file(owner, "Berletszerzodes minta.pdf", folder_id=folder), world.file(owner, "Berletszerzodes minta.pdf")
    for file in (source, beside, elsewhere):
        world.share_file(file, owner, user_id=guest)

    for_owner, for_guest = (
        {decode(item): item["score"] for item in similar(user, "file", source)["results"]} for user in (owner, guest))

    assert for_owner[beside] > for_owner[elsewhere]
    assert for_guest[beside] == for_guest[elsewhere] == for_owner[elsewhere]


def test_similar_items_of_the_same_group_come_first(world):
    me = world.user()
    group, other = world.group("Közös kör"), world.group("Másik kör")
    for target in (group, other):
        world.join(target, me)
    source = world.task(group, "Raktárkészlet egyeztetése")
    far, near = world.task(other, "Raktárkészlet egyeztetése"), world.task(group, "Raktárkészlet egyeztetése")

    assert [decode(item) for item in similar(me, "task", source)["results"]] == [near, far]


def test_an_origin_without_words_has_no_similar_items(world):
    me = world.user()
    group = world.group("Szótlan")
    world.join(group, me)

    assert similar(me, "task", world.task(group, "?!"))["total"] == 0


# --- Végpontok, a teljes lánccal (token -> jog -> keresés) ---

@pytest.fixture(scope="module")
def client():
    from api.v1.search_route import app as router

    application = FastAPI()
    application.include_router(router)
    return TestClient(application)


def test_endpoint_with_real_tokens(world, client):
    me = world.user()
    group = world.group("Végpont")
    world.join(group, me)
    task, file = world.task(group, "Cickafark szállítás"), world.file(me, "cickafark.pdf", mime_type="application/pdf")
    encoded_group = GroupID().encode(group)

    full = client.post("/v1/search", json={"Bearer": world.token(me), "query": "cickafark"})
    narrow = client.post("/v1/search", json={
        "Bearer": world.token(me), "query": "cickafark", "types": ["task", "file"], "group_ids": [encoded_group]})
    external = client.post("/v1/search", json={"Bearer": world.token(me, scope="files.read"), "query": "cickafark"})

    assert full.status_code == 200 and found({**full.json(), "counts": full.json()["counts"]}) == {task, file}
    assert full.json()["counts"] == {"task": 1, "post": 0, "minutes": 0, "file": 1, "group": 0}
    assert {decode(item) for item in narrow.json()["results"]} == {task}
    assert {decode(item) for item in external.json()["results"]} == {file}
    keys = [{item["key"] for item in client.post(
        "/v1/search", json={"Bearer": world.token(me), "query": "cickafark"}).json()["results"]} for _ in range(2)]
    assert keys[0] == keys[1] and len(keys[0]) == 2


def test_endpoint_rejects_bad_tokens_and_inactive_users(world, client):
    me, inactive = world.user(), world.user(active=False)
    for token in ("nem token", world.token(me, revoked=True), world.token(inactive)):
        for path, body in (("/v1/search", {"query": "x1"}), ("/v1/search/similar", {"type": "task", "id": "x"})):
            assert client.post(path, json={"Bearer": token, **body}).status_code == 401


def test_similar_endpoint(world, client):
    me = world.user()
    source, other = world.file(me, "Berszamfejtes 2026.xlsx"), world.file(me, "Berszamfejtes 2025.xlsx")
    token = world.token(me)
    encoded = client.post("/v1/search", json={"Bearer": token, "query": "berszamfejtes 2026"}).json()["results"][0]["id"]

    answer = client.post("/v1/search/similar", json={"Bearer": token, "type": "file", "id": encoded})
    broken = client.post("/v1/search/similar", json={"Bearer": token, "type": "file", "id": "ervenytelen"})

    assert FileID().decode(encoded) == source
    assert answer.status_code == 200 and [decode(item) for item in answer.json()["results"]] == [other]
    assert broken.status_code == 422


def test_database_errors_do_not_reveal_the_query(world, monkeypatch):
    logged = []

    def broken(*arguments):
        raise OperationalError("SELECT bizalmasszoveg", {"q": "bizalmasszoveg"}, Exception("bizalmasszoveg"))

    monkeypatch.setattr(service, "RunBranches", broken)
    monkeypatch.setattr("core.errorhandel.logger.error", lambda **fields: logged.append(str(fields)))

    with pytest.raises(HTTPException) as error:
        search(world.user(), "bizalmasszöveg")

    assert error.value.status_code == 500
    assert logged and "OperationalError" in logged[0]
    assert "bizalmas" not in ("".join(logged) + str(error.value.detail)).lower()


def test_slow_search_is_stopped_without_logging_the_query(world, monkeypatch):
    me = world.user()
    world.join(world.group("Lassú"), me)
    logged = []
    monkeypatch.setattr(service, "PrepareSession", lambda session: session.execute(
        service.select(service.func.set_config("statement_timeout", "1", True))))
    monkeypatch.setattr(service, "_normalize", lambda session, query: session.execute(
        service.select(service.func.pg_sleep(1))) and query)
    monkeypatch.setattr("core.errorhandel.logger.error", lambda **fields: logged.append(str(fields)))

    with pytest.raises(HTTPException) as error:
        search(me, "bizalmasszöveg")

    assert error.value.status_code == 503
    assert logged and "57014" in logged[0] and "bizalmas" not in "".join(logged).lower()
