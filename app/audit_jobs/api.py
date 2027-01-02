# pyright: reportUnusedFunction=false
# (a végpontok a dekorátorukon keresztül vannak használatban)
"""A globális audit nézet HTTP API-ja, az `audit-api` konténerben (szerep: worf_audit_admin, worf_audit_lookup).

A `core` modult nem tölti be, és az appal semmit nem oszt meg: saját kezelőlista, saját 2FA, IP- és CORS-korlát.
Itt van az IP-k privát kulcsa, ezért a port ne legyen nyilvános. A leírás: docs/audit_frontend_api_hu.md.
"""
import datetime
import ipaddress
import json
import logging
import os
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from audit_jobs import admin, auth, common, crypto
from services.audit.actions import AuditAction, Category

log = logging.getLogger("audit")

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
Purpose = Literal["incident", "legal_claim", "access_request", "objection", "authority_request", "erasure_request"]
# Az audit-admin saját akciói; az app enumjában nem szerepelnek.
ADMIN_ACTIONS = ("audit.login", "audit.ip_decrypted", "audit.hold_created", "gdpr.restricted",
                 "gdpr.restriction_lifted", "gdpr.erasure_requested", "gdpr.exported",
                 "gdpr.objection_decided")
MAX_WINDOW = datetime.timedelta(days=366)


@dataclass(frozen=True)
class Settings:
    admins_file: str
    allowed_nets: tuple[Network, ...]
    allowed_origins: tuple[str, ...]
    ip_private_key: str
    ip_hmac_key: str
    session_seconds: int = 30 * 60

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(o.strip().rstrip("/") for o in common.required("AUDIT_API_ALLOWED_ORIGINS").split(",") if o.strip())
        if "*" in origins:
            raise SystemExit("AUDIT_API_ALLOWED_ORIGINS nem lehet '*'.")
        nets = tuple(ipaddress.ip_network(n.strip())
                     for n in common.required("AUDIT_API_ALLOWED_NETS").split(",") if n.strip())
        return cls(common.required("AUDIT_ADMINS_FILE"), nets, origins, common.required("AUDIT_IP_PRIVATE_KEY"),
                   common.required("AUDIT_IP_HMAC_KEY"), int(os.environ.get("AUDIT_API_SESSION_MINUTES", "30")) * 60)


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(_In):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    totp: str = Field(pattern=r"^[0-9]{6}$")


class Search(_In):
    since: AwareDatetime
    until: AwareDatetime
    reason: Purpose
    username: str | None = Field(default=None, max_length=256)
    subject_id: UUID | None = None
    group_id: UUID | None = None
    category: Literal["security", "admin", "access_denied"] | None = None
    action: str | None = Field(default=None, max_length=64)
    outcome: Literal["success", "denied", "failed"] | None = None
    actor_type: Literal["user", "system", "cli", "anonymous"] | None = None
    ip: str | None = Field(default=None, max_length=45)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000)

    @model_validator(mode="after")
    def _check(self) -> "Search":
        if not datetime.timedelta(0) < self.until - self.since <= MAX_WINDOW:
            raise ValueError("az időablak 0 és 366 nap közötti lehet")
        if self.username is not None and self.subject_id is not None:
            raise ValueError("username és subject_id közül csak az egyik adható meg")
        if self.ip is not None:
            ipaddress.ip_address(self.ip)
        return self


class Reasoned(_In):
    reason: Purpose


class Hold(Reasoned):
    days: int = Field(ge=1, le=180)
    username: str | None = Field(default=None, max_length=256)
    event_id: UUID | None = None
    ip: str | None = Field(default=None, max_length=45)

    @model_validator(mode="after")
    def _one_target(self) -> "Hold":
        if sum(value is not None for value in (self.username, self.event_id, self.ip)) != 1:
            raise ValueError("pontosan egy cél adható meg: username, event_id vagy ip")
        if self.ip is not None:
            ipaddress.ip_address(self.ip)
        return self


class Target(Reasoned):
    username: str = Field(max_length=256)


class Objection(_In):
    username: str = Field(max_length=256)
    decision: Literal["upheld", "rejected"]


class Erase(_In):
    username: str = Field(max_length=256)


class Export(_In):
    username: str = Field(max_length=256)
    passphrase: str = Field(min_length=12, max_length=256)


@dataclass
class _State:
    settings: Settings
    db: Engine
    lookup: Engine
    sessions: auth.Sessions
    failures: auth.Limiter
    requests: auth.Limiter
    decrypts: auth.Limiter
    # a belépések sorban futnak: párhuzamos kérésekkel se lehessen a korlátnál többet próbálni
    login_lock: threading.Lock = field(default_factory=threading.Lock)


def _allowed(host: str, nets: tuple[Network, ...]) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return any(address in net for net in nets)


def _token(authorization: str = Header(default="")) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Bejelentkezés szükséges.")
    return token


def _current(request: Request, token: str = Depends(_token)) -> str:
    state: _State = request.app.state.audit
    name = state.sessions.resolve(auth.load_admins(state.settings.admins_file), token)
    if name is None:
        raise HTTPException(401, "Lejárt vagy érvénytelen munkamenet.")
    if state.requests.blocked(name):
        raise HTTPException(429, "Túl sok kérés.")
    state.requests.hit(name)
    return name


def _with_names(state: _State, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    subjects = {row["subject_id"] for row in rows if row["subject_id"]}
    names = admin.usernames(state.lookup, subjects)
    return [row | {"username": names.get(row["subject_id"])} for row in rows]


def _auth_routes(api: FastAPI, state: _State) -> None:
    @api.post("/auth/login")
    def login(body: Login, request: Request) -> dict[str, Any]:
        host = request.client.host if request.client else "?"
        keys = (f"ip:{host}", f"user:{body.username}")
        with state.login_lock:
            if any(state.failures.blocked(key) for key in keys):
                raise HTTPException(429, "Túl sok sikertelen próbálkozás, próbáld később.")
            admins = auth.load_admins(state.settings.admins_file)
            token = state.sessions.login(admins, body.username, body.password, body.totp)
            if token is None:
                for key in keys:
                    state.failures.hit(key)
        admin.record_login(state.db, body.username if body.username in admins else None, token is not None)
        if token is None:
            raise HTTPException(401, "Hibás név, jelszó vagy kód.")
        return {"token": token, "expires_in": state.settings.session_seconds, "username": body.username}

    @api.post("/auth/logout", status_code=204)
    def logout(token: str = Depends(_token)) -> None:
        state.sessions.logout(token)

    @api.get("/auth/me")
    def me(name: str = Depends(_current)) -> dict[str, str]:
        return {"username": name}


def _event_routes(api: FastAPI, state: _State) -> None:
    @api.get("/meta")
    def meta(name: str = Depends(_current)) -> dict[str, Any]:
        return {"categories": [c.value for c in Category],
                "actions": sorted({a.code for a in AuditAction} | set(ADMIN_ACTIONS)),
                "outcomes": ["success", "denied", "failed"], "actor_types": ["user", "system", "cli", "anonymous"],
                "reasons": list(admin.REASONS)}

    @api.post("/events")
    def events(body: Search, name: str = Depends(_current)) -> dict[str, Any]:
        subject = admin.subject_of(state.lookup, body.username) if body.username is not None else body.subject_id
        filters = admin.EventFilter(
            body.since, body.until, subject, body.group_id, body.category, body.action, body.outcome, body.actor_type,
            crypto.ip_hmac(state.settings.ip_hmac_key, body.ip) if body.ip else None)
        rows = admin.search_events(state.db, filters, body.reason, body.limit + 1, body.offset, name)
        more, rows = len(rows) > body.limit, rows[:body.limit]
        subjects = {row["actor_subject"] for row in rows if row["actor_subject"]}
        subjects |= {row["target_id"] for row in rows if row["target_type"] == "user" and row["target_id"]}
        names = admin.usernames(state.lookup, subjects)
        for row in rows:
            row["actor_username"] = names.get(row["actor_subject"])
            row["target_username"] = names.get(row["target_id"]) if row["target_type"] == "user" else None
        return {"events": rows, "limit": body.limit, "offset": body.offset, "has_more": more}

    @api.post("/events/{event_id}/ip")
    def reveal_ip(event_id: UUID, body: Reasoned, name: str = Depends(_current)) -> dict[str, str]:
        if state.decrypts.blocked(name):
            raise HTTPException(429, "Túl sok IP-visszafejtés.")
        state.decrypts.hit(name)
        return {"ip": admin.decrypt_ip(state.db, state.settings.ip_private_key, event_id, body.reason, name)}


def _gdpr_routes(api: FastAPI, state: _State) -> None:
    @api.get("/holds")
    def holds(name: str = Depends(_current)) -> dict[str, Any]:
        rows = admin.list_rows(state.db, (
            "SELECT id::text AS id, subject_id::text AS subject_id, event_id::text AS event_id,"
            " ip_hmac IS NOT NULL AS is_ip, reason_code AS reason, created_at, expires_at FROM audit.holds"
            " WHERE expires_at > now() ORDER BY created_at DESC"), name)
        return {"holds": _with_names(state, rows)}

    @api.post("/holds", status_code=201)
    def create_hold(body: Hold, name: str = Depends(_current)) -> dict[str, str]:
        admin.hold(state.db, body.reason, body.days,
                   subject=admin.subject_of(state.lookup, body.username) if body.username is not None else None,
                   event_id=body.event_id,
                   hmac_value=crypto.ip_hmac(state.settings.ip_hmac_key, body.ip) if body.ip else None, admin=name)
        return {"status": "ok"}

    @api.get("/restrictions")
    def restrictions(name: str = Depends(_current)) -> dict[str, Any]:
        rows = admin.list_rows(state.db, (
            "SELECT subject_id::text AS subject_id, reason_code AS reason, created_at FROM audit.restrictions"
            " WHERE lifted_at IS NULL ORDER BY created_at DESC"), name)
        return {"restrictions": _with_names(state, rows)}

    @api.post("/restrictions", status_code=201)
    def restrict(body: Target, name: str = Depends(_current)) -> dict[str, str]:
        admin.restrict(state.db, admin.subject_of(state.lookup, body.username), body.reason, admin=name)
        return {"status": "ok"}

    @api.post("/restrictions/lift")
    def lift(body: Target, name: str = Depends(_current)) -> dict[str, str]:
        admin.restrict(state.db, admin.subject_of(state.lookup, body.username), body.reason, lift=True, admin=name)
        return {"status": "ok"}

    @api.post("/objections", status_code=201)
    def decide(body: Objection, name: str = Depends(_current)) -> dict[str, str]:
        subject = admin.subject_of(state.lookup, body.username)
        admin.decide_objection(state.db, subject, body.decision == "upheld", name)
        return {"status": "ok"}

    @api.get("/erasures")
    def erasures(name: str = Depends(_current)) -> dict[str, Any]:
        rows = admin.list_rows(state.db, (
            "SELECT subject_id::text AS subject_id, source, requested_at, done_at FROM audit.erasures"
            " ORDER BY requested_at DESC LIMIT 500"), name)
        return {"erasures": _with_names(state, rows)}

    @api.post("/erasures", status_code=201)
    def erase(body: Erase, name: str = Depends(_current)) -> dict[str, str]:
        admin.erase(state.db, admin.subject_of(state.lookup, body.username), name)
        return {"status": "ok"}

    @api.post("/export")
    def export(body: Export, name: str = Depends(_current)) -> Response:
        subject = admin.subject_of(state.lookup, body.username)
        data = admin.export_subject(state.db, state.settings.ip_private_key, subject, name)
        blob = admin.encrypt_export(json.dumps(data, ensure_ascii=False, indent=1).encode(), body.passphrase)
        filename = f"audit-export-{datetime.date.today():%Y%m%d}.enc"
        return Response(blob, media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _error_handlers(api: FastAPI) -> None:
    @api.exception_handler(admin.NotFound)
    def not_found(_: Request, exc: admin.NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @api.exception_handler(IntegrityError)
    def conflict(_: Request, __: IntegrityError) -> JSONResponse:
        return JSONResponse({"detail": "Már van ilyen érvényes bejegyzés."}, status_code=409)

    @api.exception_handler(RequestValidationError)
    def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # a beküldött érték (jelszó is lehet) nem megy vissza a válaszban
        errors = [{"loc": list(error["loc"]), "msg": error["msg"]} for error in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)


def create_app(settings: Settings, db: Engine, lookup: Engine) -> FastAPI:
    api = FastAPI(title="WORF audit-admin", docs_url=None, redoc_url=None, openapi_url=None)
    state = _State(settings, db, lookup, auth.Sessions(settings.session_seconds),
                   failures=auth.Limiter(5, 15 * 60), requests=auth.Limiter(120, 60), decrypts=auth.Limiter(20, 60))
    api.state.audit = state
    _auth_routes(api, state)
    _event_routes(api, state)
    _gdpr_routes(api, state)
    _error_handlers(api)
    api.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins), allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["Content-Disposition"])

    @api.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Legkülső réteg: nem engedélyezett hálózatról semmi nem érhető el."""
        if not _allowed(request.client.host if request.client else "", settings.allowed_nets):
            return JSONResponse({"detail": "Erről a hálózatról nem érhető el."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return api


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings.from_env()
    auth.load_admins(settings.admins_file)  # induláskor derüljön ki, ha nem olvasható
    api = create_app(settings, common.engine(), common.engine("LOOKUP_DB_USER", "LOOKUP_DB_PASS"))
    proxy = os.environ.get("AUDIT_API_TRUSTED_PROXY", "")
    cert, key = os.environ.get("AUDIT_API_TLS_CERT") or None, os.environ.get("AUDIT_API_TLS_KEY") or None
    if not cert:
        log.warning("TLS nélkül fut: csak TLS-t végző proxy mögött vagy a gépen belülről használd.")
    uvicorn.run(api, host="0.0.0.0", port=int(os.environ.get("AUDIT_API_PORT", "8100")),  # nosec B104 - konténerben
                proxy_headers=bool(proxy), forwarded_allow_ips=proxy or None, server_header=False,
                ssl_certfile=cert, ssl_keyfile=key)


if __name__ == "__main__":
    main()
