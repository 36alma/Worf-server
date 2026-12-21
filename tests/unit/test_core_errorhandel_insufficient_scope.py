"""core.errorhandel.InsufficientScopeError — RFC 6750 §3.1 403 + WWW-Authenticate."""
import importlib

from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

errorhandel = importlib.import_module("core.errorhandel")


def test_insufficient_scope_error_raises_403_with_www_authenticate():
    try:
        errorhandel.InsufficientScopeError(
            message="missing scope", extra={}, permission="group.post.read", ip="1.2.3.4")
        assert False, "expected HTTPException"
    except HTTPException as exc:
        assert exc.status_code == 403
        www_auth = exc.headers["WWW-Authenticate"]
        assert 'error="insufficient_scope"' in www_auth
        assert 'scope="group.post.read"' in www_auth
