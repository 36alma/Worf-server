from services.audit import context as audit_context
from dataclasses import dataclass
from uuid import UUID

from mcp.server.auth.middleware.auth_context import get_access_token

from core import AuthenticationError


@dataclass(frozen=True)
class MCPIdentity:
    user_id: UUID
    ip: str
    # OAuth 2.1 scope-enforcement (mirrors RequiredPermissions.__check_scope): `scopes` is
    # the token's `scope` claim; `enforce_scope` is False only for a native (non-OAuth)
    # token, where no `client_id` claim is present and scope-narrowing does not apply.
    scopes: frozenset[str] = frozenset()
    enforce_scope: bool = False


def require_mcp_identity() -> MCPIdentity:
    """Resolve the authenticated caller's user_id/ip/scope for the running MCP tool call.

    Populated by AuthContextMiddleware from the AccessToken that
    BearerAuthASGIMiddleware attached to scope["user"] after validating the
    bearer token. Should always be present here — BearerAuthASGIMiddleware
    401s unauthenticated requests before they reach tool dispatch — this is
    a defensive guard, not a real code path.
    """
    token = get_access_token()
    if token is None:
        raise AuthenticationError(
            ip="Unknown",
            message="MCP tool invoked without an authenticated access-token context.",
            extra={},
        )
    try:
        user_id = UUID(token.client_id)
    except ValueError as exc:
        raise AuthenticationError(
            ip="Unknown",
            message="MCP access token has a non-UUID client_id.",
            extra={"client_id": str(token.client_id)},
        ) from exc

    ip = "Unknown"
    enforce_scope = False
    if token.claims is not None:
        claim_ip = token.claims.get("ip")
        if isinstance(claim_ip, str):
            ip = claim_ip
        enforce_scope = bool(token.claims.get("enforce_scope"))
    scopes = frozenset(token.scopes or [])
    audit_context.adopt(None if ip == "Unknown" else ip, user_id)
    return MCPIdentity(user_id=user_id, ip=ip, scopes=scopes, enforce_scope=enforce_scope)
