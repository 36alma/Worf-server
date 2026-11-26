"""A /v1/vote/cast ág-választása: Bearer nélkül a szavazó token kell (csak ha ANONYMOUS_VOTING be van kapcsolva),
Bearer mellett a token nem számít."""
import uuid

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

from api.v1 import vote_route  # noqa: E402
from core import config  # noqa: E402
from services.permissions import group_permissions  # noqa: E402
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


def test_anonymous_voting_is_disabled_by_default() -> None:
    assert config.ANONYMOUS_VOTING is False


def test_disabled_anonymous_voting_requires_bearer(
    client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "ANONYMOUS_VOTING", False)
    http, calls = client
    option = str(uuid.uuid4())
    assert http.post("/v1/vote/cast", json={"option_ids": [option]}).status_code == 401
    resp = http.post("/v1/vote/cast", json={"token": "abc.def", "option_ids": [option]})
    assert resp.status_code == 401
    assert calls == []


def test_disabled_anonymous_voting_blocks_token_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    # A csoportjogosultság-dekorátort megkerüljük (__wrapped__), az DB-t igényelne.
    monkeypatch.setattr(config, "ANONYMOUS_VOTING", False)
    monkeypatch.setattr(vote_route.Poll_Api, "_get_ip", staticmethod(lambda request: "127.0.0.1"))
    monkeypatch.setattr(VoteServices, "issue_token", staticmethod(lambda *a: pytest.fail("issue_token hívódott")))
    issue = next(r for r in vote_route.app.routes if getattr(r, "path", "") == "/v1/vote/token/issue")
    with pytest.raises(HTTPException) as exc:
        getattr(issue, "endpoint").__wrapped__(user=None, request=None)
    assert exc.value.status_code == 403


def test_enabled_anonymous_voting_without_bearer_token_is_required(
    client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "ANONYMOUS_VOTING", True)
    http, calls = client
    option = str(uuid.uuid4())
    assert http.post("/v1/vote/cast", json={"option_ids": [option]}).status_code == 401
    assert calls == []
    resp = http.post("/v1/vote/cast", json={"token": "abc.def", "option_ids": [option]})
    assert resp.status_code == 200 and resp.json() == {"voted": True}
    assert calls == [("abc.def", [uuid.UUID(option)])]


@pytest.mark.parametrize("anonymous", [False, True])
def test_with_bearer_the_token_reaches_the_permission_check(
    client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]], monkeypatch: pytest.MonkeyPatch, anonymous: bool,
) -> None:
    # Regresszió: a CastVote nem Bearer séma, ezért a dekorátor "A Bearer token nem található." 401-et adott.
    seen: list[str] = []

    def fake_decode(ip: str, token: str) -> None:
        seen.append(token)
        raise HTTPException(status_code=418)

    monkeypatch.setattr(group_permissions, "JWTTokenDecoded", fake_decode)
    monkeypatch.setattr(config, "ANONYMOUS_VOTING", anonymous)
    http, calls = client
    resp = http.post("/v1/vote/cast", json={
        "Bearer": "not-a-jwt", "token": "abc.def", "group_id": str(uuid.uuid4()), "poll_id": str(uuid.uuid4()),
        "option_ids": [str(uuid.uuid4())]})
    assert resp.status_code == 418
    assert seen == ["not-a-jwt"]
    assert calls == []


@pytest.mark.parametrize("missing", ["group_id", "poll_id"])
def test_with_bearer_group_and_poll_id_are_required(
    client: tuple[TestClient, list[tuple[str, list[uuid.UUID]]]], missing: str,
) -> None:
    http, calls = client
    body = {"Bearer": "not-a-jwt", "group_id": str(uuid.uuid4()), "poll_id": str(uuid.uuid4()),
            "option_ids": [str(uuid.uuid4())]}
    del body[missing]
    assert http.post("/v1/vote/cast", json=body).status_code == 422
    assert calls == []
