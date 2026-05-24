import importlib
from uuid import UUID

from tests.conftest import _prepare_env


_prepare_env()
task_route = importlib.import_module("api.v1.task_route")


def test_decode_optional_user_id_returns_none_for_missing_values():
    api = task_route.Task_Api()

    assert api._decode_optional_user_id(None) is None
    assert api._decode_optional_user_id("") is None
    assert api._decode_optional_user_id("   ") is None


def test_decode_optional_user_id_decodes_encrypted_value(monkeypatch):
    expected = UUID("12345678-1234-5678-1234-567812345678")

    class FakeUserID:
        def decode(self, raw_value: str) -> UUID:
            assert raw_value == "encrypted-user-id"
            return expected

    monkeypatch.setattr(task_route, "UserID", FakeUserID)
    api = task_route.Task_Api()

    assert api._decode_optional_user_id("encrypted-user-id") == expected
