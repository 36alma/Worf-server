from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from schemas.IN.bearer import Bearer
from services.audit import reader
from services.audit.actions import AuditAction
from services.audit.writer import record_done, subject_of
from services.auth.token.access import AccessTokenUserID
from services.permissions import RequiredPermissions
from db.session import SessionLocal
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/audit", tags=["Audit"], dependencies=[Depends(rate_limit(60, 5))])


class AuditOwnEvents(Bearer):
    """A saját audit események lekérése."""
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000)


class Audit_API:
    def __init__(self) -> None:
        self._register_routes()

    def _register_routes(self) -> None:
        @app.post("/me", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredPermissions("audit.read.own")
        def own_events(user: AuditOwnEvents, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            user_id = AccessTokenUserID(ip=GetIP(request), access_token=user.Bearer)
            with SessionLocal() as db:
                subject = subject_of(db, user_id)  # type: ignore[arg-type]
            events = reader.own_events(subject, user.limit, user.offset) if subject else []
            record_done(AuditAction.AUDIT_READ, actor=user_id)
            return {"events": events}


Audit_API()
