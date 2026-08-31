"""AccessTokenCreate — CIMD (3. fázis, FK-probléma megoldása): pontosan egy legyen
kitöltve `db_client_id`/`cimd_client_id` közül (DB CHECK constraint tükrözése Python
oldalon, tiszta hibával a DB IntegrityError helyett).
"""
import importlib
from uuid import UUID

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

accesscreate = importlib.import_module("services.auth.token.access.accesscreate")
AccessTokenCreate = accesscreate.AccessTokenCreate

_USER_ID = UUID("11111111-1111-1111-1111-111111111111")
_DB_CLIENT_ID = UUID("22222222-2222-2222-2222-222222222222")
_CIMD_CLIENT_ID = "https://client.example/oauth-client.json"


def test_neither_set_raises_before_any_db_access():
    with pytest.raises(HTTPException) as exc:
        AccessTokenCreate(ip="1.2.3.4", user_id=_USER_ID, db_client_id=None)
    assert exc.value.status_code == 500


def test_both_set_raises_before_any_db_access():
    with pytest.raises(HTTPException) as exc:
        AccessTokenCreate(
            ip="1.2.3.4", user_id=_USER_ID, db_client_id=_DB_CLIENT_ID,
            cimd_client_id=_CIMD_CLIENT_ID)
    assert exc.value.status_code == 500
