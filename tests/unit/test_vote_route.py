"""A /v1/vote/cast ág-választása: Bearer nélkül a szavazó token kell, Bearer mellett a token nem számít."""
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

from api.v1 import vote_route  # noqa: E402
from services.vote import VoteServices  # noqa: E402


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, list[tuple[str, list[uuid.UUID]]]]:
    calls: list[tuple[str, list[uuid.UUID]]] = []
    monkeypatch.setattr(
        VoteServices, "cast_vote_with_token",
        staticmethod(lambda ip, raw_token, option_ids: calls.append((raw_token, option_ids))))
    app = FastAPI()
    app.include_router(vote_route.app)
    return TestClient(app), calls


def test_without_bearer_token_is_required(client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]]) -> None:
    http, calls = client
    option = str(uuid.uuid4())
    assert http.post("/v1/vote/cast", json={"option_ids": [option]}).status_code == 401
    assert calls == []
    resp = http.post("/v1/vote/cast", json={"token": "abc.def", "option_ids": [option]})
    assert resp.status_code == 200 and resp.json() == {"voted": True}
    assert calls == [("abc.def", [uuid.UUID(option)])]


def test_with_bearer_the_token_path_is_not_used(client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]]) -> None:
    http, calls = client
    resp = http.post("/v1/vote/cast", json={
        "Bearer": "not-a-jwt", "token": "abc.def", "group_id": "x", "poll_id": str(uuid.uuid4()),
        "option_ids": [str(uuid.uuid4())]})
    assert resp.status_code in (401, 403, 422)
    assert calls == []
