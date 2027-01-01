"""A dashboard végpontok bekötése: útvonalak, kérés-séma, a szolgáltatások paraméterátadása, hibakezelés."""
import datetime
import importlib
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

USER_ID = uuid.uuid4()
APP_DIR = Path(__file__).resolve().parents[2] / "app"
NEW_PATHS = {
    "/v1/dashboard/summary", "/v1/dashboard/activity", "/v1/task/panel/all", "/v1/group/calendar/upcoming/all",
}


@pytest.fixture(scope="module")
def client():
    """Csak az érintett routerekből épített mini alkalmazás: nincs adatbázis, migráció és `static` mappa."""
    from fastapi import FastAPI

    application = FastAPI()
    for module_name in ("api.v1.dashboard_route", "api.v1.task_route", "api.v1.group_route"):
        application.include_router(importlib.import_module(module_name).app)
    return TestClient(application, raise_server_exceptions=False)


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


def _authenticated(monkeypatch, module_name: str) -> None:
    module = importlib.import_module(module_name)
    monkeypatch.setattr(module, "AccessTokenUserID", lambda ip, access_token: USER_ID)


def test_new_endpoints_are_registered_as_post_routes_in_the_real_app(real_app):
    methods = {route.path: route.methods for route in real_app.routes if getattr(route, "path", "") in NEW_PATHS}
    assert set(methods) == NEW_PATHS
    assert all(route_methods == {"POST"} for route_methods in methods.values())


def test_summary_route_passes_the_token_user(client, monkeypatch):
    _authenticated(monkeypatch, "api.v1.dashboard_route")
    seen = {}

    def fake(ip, user_id):
        seen["user_id"] = user_id
        return {"group_count": 3}

    monkeypatch.setattr(importlib.import_module("api.v1.dashboard_route"), "GetDashboardSummary", fake)

    response = client.post("/v1/dashboard/summary", json={"Bearer": "token"})

    assert response.status_code == 200 and response.json() == {"group_count": 3}
    assert seen["user_id"] == USER_ID


def test_activity_route_forwards_parameters(client, monkeypatch):
    _authenticated(monkeypatch, "api.v1.dashboard_route")
    seen = {}

    def fake(**kwargs):
        seen.update(kwargs)
        return {"items": [], "next_before": None}

    monkeypatch.setattr(importlib.import_module("api.v1.dashboard_route"), "ListDashboardActivity", fake)

    response = client.post("/v1/dashboard/activity", json={
        "Bearer": "token", "before": "abc", "load_number": 5, "group_id": "g", "types": ["task"]})

    assert response.status_code == 200
    assert (seen["user_id"], seen["before"], seen["load_number"], seen["group_id"], seen["types"]) == (
        USER_ID, "abc", 5, "g", ["task"])


def test_task_panel_all_route_uses_witness_style_paging_names(client, monkeypatch):
    _authenticated(monkeypatch, "api.v1.task_route")
    seen = {}

    def fake(self, **kwargs):
        seen.update(kwargs)
        return {"tasks": [], "total_tasks": 0, "total_pages": 0, "current_page": 2}

    task_route = importlib.import_module("api.v1.task_route")
    monkeypatch.setattr(task_route.TaskServices, "get_task_panel_all", fake, raising=True)

    response = client.post("/v1/task/panel/all", json={"Bearer": "t", "page_number": 2, "load_number": 10, "overdue_only": True})

    assert response.status_code == 200 and response.json()["current_page"] == 2
    assert (seen["page_number"], seen["load_number"], seen["scope"], seen["overdue_only"], seen["exclude_done"]) == (
        2, 10, "assigned_to_me", True, False)


def test_calendar_route_accepts_from_to_and_rejects_bad_windows(client, monkeypatch):
    _authenticated(monkeypatch, "api.v1.group_route")
    seen = {}

    def fake(**kwargs):
        seen.update(kwargs)
        return {"events": [], "total_events": 0, "total_pages": 0, "current_page": 1}

    monkeypatch.setattr(importlib.import_module("api.v1.group_route"), "PageUpcomingEvents", fake)

    ok = client.post("/v1/group/calendar/upcoming/all", json={
        "Bearer": "t", "from": "2026-06-01T00:00:00Z", "to": "2026-06-08T00:00:00Z"})
    reversed_window = client.post("/v1/group/calendar/upcoming/all", json={
        "Bearer": "t", "from": "2026-06-08T00:00:00Z", "to": "2026-06-01T00:00:00Z"})

    assert ok.status_code == 200
    assert seen["from_utc"] == datetime.datetime(2026, 6, 1, tzinfo=datetime.timezone.utc)
    assert reversed_window.status_code >= 400 and reversed_window.status_code < 500


@pytest.mark.parametrize("path", sorted(NEW_PATHS))
def test_request_validation(client, path):
    assert client.post(path, json={}).status_code == 422  # hiányzó Bearer
    assert client.post(path, json={"Bearer": "t", "ismeretlen": 1}).status_code == 422  # extra mező tiltott


@pytest.mark.parametrize("path", sorted(NEW_PATHS))
def test_invalid_token_is_rejected_before_any_query(client, path):
    response = client.post(path, json={"Bearer": "ez-nem-jwt"})
    assert response.status_code in (401, 403)


def test_witness_payloads_carry_group_name(monkeypatch):
    minutes_route = importlib.import_module("api.v1.minutes_route")
    group_id = uuid.uuid4()
    monkeypatch.setattr(
        minutes_route, "GroupNamesByID", lambda ip, group_ids: {group_id: "DÖK"})

    payloads = minutes_route.Minutes_API._encode_pending_payloads(
        "127.0.0.1", [{"id": uuid.uuid4(), "group_id": group_id, "subject": "Ülés"}])

    assert payloads[0]["group_name"] == "DÖK" and payloads[0]["subject"] == "Ülés"
    assert isinstance(payloads[0]["group_id"], str) and payloads[0]["group_id"] != str(group_id)
