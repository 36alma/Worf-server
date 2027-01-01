"""Kérésenkénti audit kontextus: IP, szereplő, OAuth kliens, request_id."""
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from uuid import UUID

from uuid6 import uuid7


@dataclass
class AuditContext:
    ip: str | None = None
    actor_id: UUID | None = None
    client_id: str | None = None
    actor_type: str | None = None
    path: str = ""
    request_id: UUID = field(default_factory=uuid7)


_current: ContextVar[AuditContext | None] = ContextVar("audit_context", default=None)


def begin(ip: str | None, path: str = "", actor_type: str | None = None) -> "Token[AuditContext | None]":
    return _current.set(AuditContext(ip=ip, path=path, actor_type=actor_type))


def end(token: "Token[AuditContext | None]") -> None:
    _current.reset(token)


def current() -> AuditContext | None:
    return _current.get()


def adopt(ip: str | None, actor_id: UUID) -> None:
    """MCP tool híváshoz: a tool más taskban futhat, mint a HTTP kérés, ezért mindig friss kontextust kap."""
    previous = _current.get()
    _current.set(AuditContext(ip=(previous.ip if previous else None) or ip, actor_id=actor_id, path="/mcp"))


def set_actor(actor_id: UUID, client_id: str | None = None) -> None:
    """A hitelesítés hívja. Kérésen kívül (scheduler, script) nincs hatása."""
    context = _current.get()
    if context is not None:
        context.actor_id = actor_id
        if client_id:
            context.client_id = client_id
