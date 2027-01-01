from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from core import ValidationError
from models import user_model
from schemas.IN.bearer import Bearer
from services.audit import reader
from services.audit.actions import AuditAction
from services.audit.writer import record_done, subject_of
from services.auth.token.access import AccessTokenUserID
from services.group.utils.get import GroupID
from services.permissions import RequiredGroupPermissions, RequiredPermissions
from db.session import SessionLocal
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/audit", tags=["Audit"], dependencies=[Depends(rate_limit(60, 5))])


class AuditOwnEvents(Bearer):
    """A saját audit események lekérése."""
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000)


class AuditGroupEvents(Bearer):
    """Egy csoport adminisztratív audit eseményei."""
    group_id: str = Field(max_length=256)
    action: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000)


def _group_uuid(value: str) -> UUID:
    """Ugyanazt fogadja el, mint a jogosultság-ellenőrzés: titkosított group ID vagy UUID."""
    try:
        return GroupID().decode(value.strip())
    except ValidationError:
        return UUID(value.strip())


def _usernames(subjects: set[str]) -> dict[str, str]:
    """Audit azonosító -> felhasználónév; a törölt fiókoké hiányzik."""
    if not subjects:
        return {}
    with SessionLocal() as db:
        rows = db.query(user_model.User.audit_subject_id, user_model.User.username).filter(
            user_model.User.audit_subject_id.in_([UUID(subject) for subject in subjects])).all()
    return {str(row[0]): row[1] for row in rows}


def _with_names(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Az audit azonosítók helyett nevet ad; a belső azonosítók nem kerülnek ki."""
    wanted = {row["actor_subject"] for row in rows if row["actor_subject"]}
    wanted |= {row["target_id"] for row in rows if row["target_type"] == "user" and row["target_id"]}
    names = _usernames(wanted)
    result: list[dict[str, Any]] = []
    for row in rows:
        item = {key: value for key, value in row.items() if key not in ("actor_subject", "target_id")}
        item["actor"] = row["actor_type"]
        del item["actor_type"]
        item["actor_username"] = names.get(row["actor_subject"])
        item["target_username"] = names.get(row["target_id"]) if row["target_type"] == "user" else None
        result.append(item)
    return result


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

        @app.post("/group", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.audit.read")
        def group_events(user: AuditGroupEvents, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            user_id = AccessTokenUserID(ip=GetIP(request), access_token=user.Bearer)
            group_id = _group_uuid(user.group_id)
            events = _with_names(reader.group_events(group_id, user.action, user.limit, user.offset))
            # group_id nélkül: a megtekintések ne szemeteljék tele magát a csoportnézetet
            record_done(AuditAction.AUDIT_READ, actor=user_id, target=group_id, target_type="group")
            return {"events": events}


Audit_API()
