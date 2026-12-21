"""GetAllGroup: a tagok nélküli csoport letszáma 0 (a korábbi halott
`except RecordNotFoundError` ág helyett; a hívott függvény üres listát ad)."""
import importlib
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from conftest import _prepare_env

_prepare_env()

mod = importlib.import_module("services.group.utils.get.all_group")


def _session_with(groups):
    session = MagicMock()
    session.__enter__.return_value = session
    session.query.return_value.all.return_value = groups
    return session


def test_group_without_members_has_zero_member_number(monkeypatch):
    gid = uuid.uuid4()
    group = SimpleNamespace(id=gid, name="g", description=None)
    monkeypatch.setattr(mod, "SessionLocal", lambda: _session_with([group]))
    monkeypatch.setattr(mod, "GetGroupMemberLenFromGroupID", lambda ip, group_id: 0)
    result = mod.GetAllGroup(ip="127.0.0.1")
    assert len(result) == 1
    assert result[0]["member_number"] == 0
    assert result[0]["name"] == "g"
