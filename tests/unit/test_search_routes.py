"""A kereső végpontok bekötése: útvonalak, kérés-séma, OAuth-scope, felhasználónkénti keret, OpenAPI-leírás.
A tényleges keresést a `tests/integration/test_search_postgres.py` ellenőrzi valódi Postgresen."""
import datetime
import importlib
import threading
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

from api.v1 import search_route  # noqa: E402
from services.files.utils.get.files_id import FileID  # noqa: E402
from services.group.utils.get.group_id import GroupID  # noqa: E402
from services.search import KINDS, access  # noqa: E402
from utils.rate_limiter import UserRateLimit  # noqa: E402

USER_ID = uuid.uuid4()
APP_DIR = Path(__file__).resolve().parents[2] / "app"
EMPTY = {"total": 0, "counts": {}, "fuzzy": False, "limit": 20, "offset": 0, "results": []}


@pytest.fixture(scope="module")
def client():
    application = FastAPI()
    application.include_router(search_route.app)
    return TestClient(application, raise_server_exceptions=False)


@pytest.fixture()
def calls(monkeypatch):
    """Bejelentkezett hívó; a szolgáltatások csak feljegyzik, mivel hívták őket."""
    seen: list[dict] = []

    def record(**arguments):
        seen.append(arguments)
        return EMPTY

    monkeypatch.setattr(
        search_route, "CallerFromToken", lambda ip, access_token: access.SearchCaller(user_id=uuid.uuid4()))
    monkeypatch.setattr(search_route, "SearchAll", record)
    monkeypatch.setattr(search_route, "FindSimilar", record)
    return seen


def test_defaults_search_everything(client, calls):
    response = client.post("/v1/search", json={"Bearer": "token", "query": "admin"})

    assert response.status_code == 200
    assert response.json() == {**EMPTY, "counts": dict.fromkeys(KINDS, 0)}
    filters = calls[0]["filters"]
    assert filters.kinds == frozenset(KINDS) and filters.group_ids is None
    assert (filters.mine, filters.include_archived, calls[0]["limit"], calls[0]["offset"]) == (False, False, 20, 0)


def test_every_filter_reaches_the_service(client, calls):
    group = uuid.uuid4()

    response = client.post("/v1/search", json={
        "Bearer": "token", "query": "admin", "types": ["task", "file"], "group_ids": [GroupID().encode(group)],
        "date_from": "2026-12-01", "date_to": "2026-12-23T10:00:00+01:00", "mine": True, "include_archived": True,
        "limit": 5, "offset": 10})

    assert response.status_code == 200
    filters = calls[0]["filters"]
    assert filters.kinds == {"task", "file"} and filters.group_ids == {group}
    assert filters.date_from == datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)
    assert filters.date_to == datetime.datetime(2026, 12, 23, 9, tzinfo=datetime.timezone.utc)
    assert filters.mine and filters.include_archived
    assert (calls[0]["query"], calls[0]["limit"], calls[0]["offset"]) == ("admin", 5, 10)


@pytest.mark.parametrize("body", [
    {}, {"query": ""}, {"query": "x" * 201}, {"query": "a", "types": ["notification"]}, {"query": "a", "types": []},
    {"query": "a", "limit": 0}, {"query": "a", "limit": 51}, {"query": "a", "offset": -1}, {"query": "a", "offset": 1001},
    {"query": "a", "group_ids": []}, {"query": "a", "group_ids": ["x"] * 51}, {"query": "a", "group_ids": ["nem azonosito"]},
    {"query": "a", "date_from": "tegnap"}, {"query": "a", "ismeretlen": 1},
])
def test_invalid_requests_are_rejected(client, calls, body):
    assert client.post("/v1/search", json={"Bearer": "token", **body}).status_code == 422
    assert calls == []


def test_similar_route(client, calls):
    file = uuid.uuid4()

    response = client.post("/v1/search/similar", json={
        "Bearer": "token", "type": "file", "id": FileID().encode(file), "types": ["task"], "limit": 3})

    assert response.status_code == 200
    assert (calls[0]["kind"], calls[0]["item_id"], calls[0]["kinds"], calls[0]["limit"]) == ("file", file, ["task"], 3)
    for body in ({"type": "file", "id": "x"}, {"type": "event", "id": "x"}, {"type": "file"}):
        assert client.post("/v1/search/similar", json={"Bearer": "token", **body}).status_code == 422


@pytest.mark.parametrize("payload, scopes", [
    ({"sub": "x"}, None),
    ({"client_id": "kliens", "scope": "files.read group.task.read"}, {"files.read", "group.task.read"}),
    ({"client_id": "kliens"}, set()),
    ({"client_id": "kliens", "scope": None}, set()),
])
def test_external_clients_are_limited_to_their_scopes(monkeypatch, payload, scopes):
    monkeypatch.setattr(access, "JWTTokenDecoded", lambda ip, token: payload)
    monkeypatch.setattr(access, "AccessTokenUserID", lambda ip, access_token: USER_ID)

    caller = access.CallerFromToken(ip="127.0.0.1", access_token="token")

    assert caller == access.SearchCaller(user_id=USER_ID, scopes=None if scopes is None else frozenset(scopes))


@pytest.mark.parametrize("unreadable", [None, {}, False])
def test_an_unreadable_token_is_never_treated_as_unlimited(monkeypatch, unreadable):
    monkeypatch.setattr(access, "JWTTokenDecoded", lambda ip, token: unreadable)
    monkeypatch.setattr(access, "AccessTokenUserID", lambda ip, access_token: USER_ID)

    with pytest.raises(HTTPException) as error:
        access.CallerFromToken(ip="127.0.0.1", access_token="token")

    assert error.value.status_code == 401


def test_each_user_has_a_separate_budget():
    limit = UserRateLimit("teszt", times=3, minutes=1)
    for _ in range(3):
        limit.check(ip="127.0.0.1", key="egyik")

    with pytest.raises(HTTPException) as error:
        limit.check(ip="127.0.0.1", key="egyik")

    assert error.value.status_code == 429
    limit.check(ip="127.0.0.1", key="masik")


def test_the_budget_is_exact_for_parallel_requests():
    limit, allowed, lock = UserRateLimit("teszt", times=50, minutes=1), [], threading.Lock()

    def call() -> None:
        for _ in range(20):
            try:
                limit.check(ip="127.0.0.1", key="felhasznalo")
            except HTTPException:
                continue
            with lock:
                allowed.append(1)

    threads = [threading.Thread(target=call) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(allowed) == 50


def test_both_endpoints_share_the_user_budget(client, calls, monkeypatch):
    monkeypatch.setattr(
        search_route, "CallerFromToken", lambda ip, access_token: access.SearchCaller(user_id=USER_ID))
    body = {"Bearer": "token", "type": "file", "id": FileID().encode(uuid.uuid4())}
    answers = [client.post("/v1/search", json={"Bearer": "token", "query": "x1"}).status_code for _ in range(119)]
    answers += [client.post("/v1/search/similar", json=body).status_code for _ in range(2)]

    assert answers == [200] * 120 + [429]


@pytest.fixture(scope="module")
def real_app():
    """A teljes alkalmazás (a `static` mappa miatt az `app/` könyvtárból importálva)."""
    from unittest.mock import patch

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.chdir(APP_DIR)
        with (
            patch("db.schema_check.check_schema_version", return_value=None),
            patch("conf.default.LoadDefaultConfig.__call__", return_value=True),
        ):
            return importlib.reload(importlib.import_module("main")).app


def test_the_real_app_documents_both_endpoints(real_app):
    schema = real_app.openapi()

    for path, request_name in (("/v1/search", "SearchQuery"), ("/v1/search/similar", "SearchSimilar")):
        assert set(schema["paths"][path]) == {"post"}
        operation = schema["paths"][path]["post"]
        assert operation["summary"] and operation["description"]
        assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(f"/{request_name}")
        answer = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        assert answer.endswith("/SearchResponse")
        fields = schema["components"]["schemas"][request_name]["properties"]
        assert all("description" in field for name, field in fields.items() if name not in ("Bearer", "content-type"))
    hits = schema["components"]["schemas"]["SearchResponse"]["properties"]["results"]["items"]
    assert set(hits["discriminator"]["mapping"]) == set(KINDS)
