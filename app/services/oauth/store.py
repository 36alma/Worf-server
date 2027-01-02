"""Redis-alapú OAuth tárak.

- authorization request: az interaktív login+consent lépéseket átívelő pending kérés
  (client_id, redirect_uri, PKCE, scope, state, resource), `request_id` alatt — egyszer
  használatos.
- authorization code: a kiadott kód -> user_id + kérés-paraméterek, egyszer használatos.
- security session: a `/oauth/security` oldal sikeres jelszó (és 2FA) utáni rövid munkamenete.
- CIMD (services/oauth/cimd.py, 1. fázis, IZOLÁLT modul): lekért kliens-metaadat cache
  és admin denylist — nem egyszer használatos, TTL-lel (cache) ill. tartósan (denylist).

A `services/files/token_service.py` `setex`/`getdel` idiómáját követi (decode_responses=True).
"""
import hashlib
import json
import secrets
from typing import Any

import redis as sync_redis

from core import config

_redis = sync_redis.Redis(
    host=config.REDIS_HOST,
    port=int(config.REDIS_PORT),
    decode_responses=True,
)

_AUTHZ_REQUEST_PREFIX = "oauth:authz_req:"
_AUTHZ_CODE_PREFIX = "oauth:authz_code:"
_CLIENT_ASSERTION_JTI_PREFIX = "oauth:client_jti:"
_SECURITY_SESSION_PREFIX = "oauth:security:"
_CIMD_DOC_PREFIX = "oauth:cimd_doc:"
_CIMD_DENIED_PREFIX = "oauth:cimd_denied:"
# Az interaktív login+MFA+consent lépésekre adott idő.
_AUTHZ_REQUEST_TTL_SECONDS = 600


def create_authorization_request(data: dict[str, Any]) -> str:
    request_id = secrets.token_urlsafe(32)
    _redis.setex(_AUTHZ_REQUEST_PREFIX + request_id, _AUTHZ_REQUEST_TTL_SECONDS, json.dumps(data))
    return request_id


def get_authorization_request(request_id: str) -> dict[str, Any] | None:
    raw = _redis.get(_AUTHZ_REQUEST_PREFIX + request_id)
    if raw is None:
        return None
    assert isinstance(raw, str)
    return json.loads(raw)


def update_authorization_request(request_id: str, data: dict[str, Any]) -> None:
    """A pending kérés felülírása ugyanazon request_id alatt, a TTL megújításával."""
    _redis.setex(_AUTHZ_REQUEST_PREFIX + request_id, _AUTHZ_REQUEST_TTL_SECONDS, json.dumps(data))


def delete_authorization_request(request_id: str) -> None:
    _redis.delete(_AUTHZ_REQUEST_PREFIX + request_id)


def create_security_session(data: dict[str, Any]) -> str:
    session_id = secrets.token_urlsafe(32)
    save_security_session(session_id, data)
    return session_id


def save_security_session(session_id: str, data: dict[str, Any]) -> None:
    _redis.setex(_SECURITY_SESSION_PREFIX + session_id, _AUTHZ_REQUEST_TTL_SECONDS, json.dumps(data))


def get_security_session(session_id: str) -> dict[str, Any] | None:
    raw = _redis.get(_SECURITY_SESSION_PREFIX + session_id)
    if raw is None:
        return None
    assert isinstance(raw, str)
    data: dict[str, Any] = json.loads(raw)
    return data


def delete_security_session(session_id: str) -> None:
    _redis.delete(_SECURITY_SESSION_PREFIX + session_id)


def create_authorization_code(data: dict[str, Any], ttl_seconds: int) -> str:
    code = secrets.token_urlsafe(32)
    _redis.setex(_AUTHZ_CODE_PREFIX + code, ttl_seconds, json.dumps(data))
    return code


def consume_authorization_code(code: str) -> dict[str, Any] | None:
    """A kódot atomikusan kiolvassa ÉS törli (GETDEL) — egyszer használatos."""
    raw = _redis.getdel(_AUTHZ_CODE_PREFIX + code)
    if raw is None:
        return None
    assert isinstance(raw, str)
    return json.loads(raw)


def mark_client_assertion_jti(jti: str, ttl_seconds: int) -> bool:
    """RFC 7523 client_assertion replay-védelem: True, ha ez a jti első bemutatása
    (a hívó folytathatja), False, ha már látott jti (replay, a hívó utasítsa el)."""
    return bool(_redis.set(_CLIENT_ASSERTION_JTI_PREFIX + jti, "1", nx=True, ex=ttl_seconds))


def _cimd_key(prefix: str, client_id_url: str) -> str:
    return prefix + hashlib.sha256(client_id_url.encode("utf-8")).hexdigest()


def cimd_get_cached(client_id_url: str) -> dict[str, object] | None:
    raw = _redis.get(_cimd_key(_CIMD_DOC_PREFIX, client_id_url))
    if raw is None:
        return None
    assert isinstance(raw, str)
    return json.loads(raw)


def cimd_cache_put(client_id_url: str, data: dict[str, object], ttl_seconds: int) -> None:
    _redis.setex(_cimd_key(_CIMD_DOC_PREFIX, client_id_url), ttl_seconds, json.dumps(data))


def cimd_is_denied(client_id_url: str) -> bool:
    return bool(_redis.exists(_cimd_key(_CIMD_DENIED_PREFIX, client_id_url)))


def cimd_deny(client_id_url: str) -> None:
    """Admin denylist — tartós (nincs TTL), amíg `cimd_undeny` explicit fel nem oldja."""
    _redis.set(_cimd_key(_CIMD_DENIED_PREFIX, client_id_url), "1")
    # A cache-ben lévő (esetleg már hitelesnek tekintett) bejegyzést is azonnal töröljük —
    # a tiltás ne várjon a cache TTL lejártáig.
    _redis.delete(_cimd_key(_CIMD_DOC_PREFIX, client_id_url))


def cimd_undeny(client_id_url: str) -> None:
    _redis.delete(_cimd_key(_CIMD_DENIED_PREFIX, client_id_url))
