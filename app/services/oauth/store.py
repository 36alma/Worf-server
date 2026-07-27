"""Redis-alapú, egyszer használatos OAuth tárak.

- authorization request: az interaktív login+consent lépéseket átívelő pending kérés
  (client_id, redirect_uri, PKCE, scope, state, resource), `request_id` alatt.
- authorization code: a kiadott kód -> user_id + kérés-paraméterek, egyszer használatos.

A `services/files/token_service.py` `setex`/`getdel` idiómáját követi (decode_responses=True).
"""
import json
import secrets

import redis as sync_redis

from core import config

_redis = sync_redis.Redis(
    host=config.REDIS_HOST,
    port=int(config.REDIS_PORT),
    decode_responses=True,
)

_AUTHZ_REQUEST_PREFIX = "oauth:authz_req:"
_AUTHZ_CODE_PREFIX = "oauth:authz_code:"
# Az interaktív login+MFA+consent lépésekre adott idő.
_AUTHZ_REQUEST_TTL_SECONDS = 600


def create_authorization_request(data: dict) -> str:
    request_id = secrets.token_urlsafe(32)
    _redis.setex(_AUTHZ_REQUEST_PREFIX + request_id, _AUTHZ_REQUEST_TTL_SECONDS, json.dumps(data))
    return request_id


def get_authorization_request(request_id: str) -> dict | None:
    raw = _redis.get(_AUTHZ_REQUEST_PREFIX + request_id)
    if raw is None:
        return None
    assert isinstance(raw, str)
    return json.loads(raw)


def update_authorization_request(request_id: str, data: dict) -> None:
    """A pending kérés felülírása ugyanazon request_id alatt, a TTL megújításával."""
    _redis.setex(_AUTHZ_REQUEST_PREFIX + request_id, _AUTHZ_REQUEST_TTL_SECONDS, json.dumps(data))


def delete_authorization_request(request_id: str) -> None:
    _redis.delete(_AUTHZ_REQUEST_PREFIX + request_id)


def create_authorization_code(data: dict, ttl_seconds: int) -> str:
    code = secrets.token_urlsafe(32)
    _redis.setex(_AUTHZ_CODE_PREFIX + code, ttl_seconds, json.dumps(data))
    return code


def consume_authorization_code(code: str) -> dict | None:
    """A kódot atomikusan kiolvassa ÉS törli (GETDEL) — egyszer használatos."""
    raw = _redis.getdel(_AUTHZ_CODE_PREFIX + code)
    if raw is None:
        return None
    assert isinstance(raw, str)
    return json.loads(raw)
