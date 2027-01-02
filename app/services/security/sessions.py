"""Munkamenetek eszközönként. Egy munkamenet egy refresh-család; refresh token nélkül egy access token."""
import datetime
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import or_

from core import (AuthenticationError, PermissionDeniedError, RecordNotFoundError, UserNotFoundError, config,
                  passwordmanger)
from db.session import SessionLocal
from models import devices_model, oauth_access_tokens_model, oauth_refresh_tokens_model, oauthclient_model
from models import push_tokens_model, user_model
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.auth.auth_utils import jwttokendecoded
from services.auth.MFA import backup_codes
from services.auth.MFA.utils.limits import check_mfa_attempt
from services.auth.token.access import AccessTokenUserID
from services.auth.token.refresh.family_revocation import revoke_family_tokens
from services.auth.token.session_revocation import revoke_user_sessions
from services.permissions.coverage import require_coverage
from services.security.admin import require_fresh_totp

Access = oauth_access_tokens_model.OAuthAccessToken
Refresh = oauth_refresh_tokens_model.OAuthRefreshToken


@dataclass(frozen=True)
class Current:
    user_id: UUID
    jti: str
    session_id: UUID
    device_id: UUID | None


@dataclass(frozen=True)
class _Session:
    session_id: UUID
    access_id: UUID
    family_id: UUID | None
    refresh_id: str | None
    device_id: UUID | None
    is_app: bool
    own_client: bool
    client_id: UUID | None
    cimd_client_id: str | None
    jti: str
    created_at: datetime.datetime


def _own_clients(db: Any) -> frozenset[Any]:
    """A saját kliensek (`OAUTH_FIRST_PARTY_CLIENT_IDS`) úgy, ahogy az access token tárolja őket:
    CIMD URL vagy a regisztrált kliens belső azonosítója."""
    ids = config.OAUTH_FIRST_PARTY_CLIENT_IDS
    own: set[Any] = {item for item in ids if item.startswith("https://")}
    registered = [UUID(item) for item in ids if item not in own]
    if registered:
        Client = oauthclient_model.OAuthClient
        own.update(row[0] for row in db.query(Client.id).filter(Client.client_id.in_(registered)).all())
    return frozenset(own)


def _is_own(access: Any, own: frozenset[Any]) -> bool:
    return (access.cimd_client_id or access.client_id) in own


def _is_app(access: Any, refresh: Any, own: frozenset[Any]) -> bool:
    """Külső alkalmazás tokenje-e. A saját kliens OAuth tokenje nem az."""
    if _is_own(access, own):
        return False
    return (access.scopes is not None or access.cimd_client_id is not None
            or (refresh is not None and refresh.client_id is not None))


def _entry(access: Any, refresh: Any, own: frozenset[Any]) -> _Session:
    family_id = refresh.family_id if refresh is not None else None
    return _Session(
        session_id=family_id or access.id, access_id=access.id, family_id=family_id,
        refresh_id=refresh.id if refresh is not None else None, device_id=access.device_id,
        is_app=_is_app(access, refresh, own), own_client=_is_own(access, own), client_id=access.client_id, cimd_client_id=access.cimd_client_id,
        jti=access.token, created_at=access.created_at)


def _active(user_id: UUID) -> list[_Session]:
    """Az élő munkamenetek: érvényes refresh tokennel rendelkezők, és a refresh nélküli élő access tokenek."""
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as db:
        refreshed = db.query(Access, Refresh).join(Refresh, Refresh.access_token_id == Access.id).filter(
            Refresh.user_id == user_id, ~Refresh.revoked, Refresh.expires_at > now).all()
        bare = db.query(Access).outerjoin(Refresh, Refresh.access_token_id == Access.id).filter(
            Access.user_id == user_id, ~Access.revoked, Access.expires_at > now, Refresh.id.is_(None)).all()
        own = _own_clients(db)
        return [_entry(a, r, own) for a, r in refreshed] + [_entry(a, None, own) for a in bare]


def current_session(ip: str, bearer: str) -> Current:
    """A kérő munkamenete. Csak a saját alkalmazás tokenjével (natív, vagy saját OAuth kliens):
    harmadik fél nem kezelhet munkameneteket."""
    user_id = AccessTokenUserID(ip=ip, access_token=bearer)
    payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=bearer)
    jti = str(payload["jti"]) if payload else ""
    with SessionLocal() as db:
        access = db.query(Access).filter(Access.token == jti).first()
        if access is None:
            raise AuthenticationError(ip=ip, message="Érvénytelen munkamenet.", extra={})
        refresh = db.query(Refresh).filter(Refresh.access_token_id == access.id).first()
        own = _own_clients(db)
        if _is_app(access, refresh, own):
            message = "Ez a művelet csak a WORF alkalmazásból érhető el."
            raise PermissionDeniedError(ip=ip, message=message, client_message=message, extra={})
        entry = _entry(access, refresh, own)
    return Current(user_id=user_id, jti=jti, session_id=entry.session_id,  # type: ignore[arg-type]
                   device_id=entry.device_id)


def current_device_id(bearer: str, ip: str) -> UUID | None:
    """A kérő access tokenjéhez tartozó eszköz (a push token összekötéséhez)."""
    payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=bearer)
    if not payload:
        return None
    with SessionLocal() as db:
        row = db.query(Access.device_id).filter(Access.token == str(payload["jti"])).first()
        return row[0] if row else None


def _describe(entries: list[_Session], current: UUID | None) -> dict[str, Any]:
    """A felhasználónak mutatott adatok: név, platform, utolsó használat napja. IP és user-agent nincs."""
    Devices, Client = devices_model.Devices, oauthclient_model.OAuthClient
    device_ids = {entry.device_id for entry in entries if entry.device_id}
    client_ids = {entry.client_id for entry in entries if entry.client_id}
    devices: dict[UUID, tuple[str | None, str | None, datetime.datetime | None]] = {}
    clients: dict[UUID, str] = {}
    with SessionLocal() as db:
        if device_ids:
            for device in db.query(Devices).filter(Devices.id.in_(device_ids)).all():
                devices[device.id] = (device.label, device.type, device.last_authentication)
        if client_ids:
            for client in db.query(Client).filter(Client.id.in_(client_ids)).all():
                clients[client.id] = client.name
    result: dict[str, Any] = {"devices": [], "apps": []}
    for entry in sorted(entries, key=lambda item: item.created_at, reverse=True):
        device = devices.get(entry.device_id) if entry.device_id else None
        label, platform, used = device or (None, None, None)
        last_used: datetime.datetime = used or entry.created_at
        item: dict[str, Any] = {"session_id": entry.session_id, "current": entry.session_id == current,
                                "last_used": last_used.date().isoformat()}
        if entry.is_app:
            item["name"] = clients.get(entry.client_id) or entry.cimd_client_id  # type: ignore[arg-type]
            result["apps"].append(item)
        else:
            # name és platform None: a funkció bevezetése előtti, ismeretlen eszköz
            if label is None and entry.own_client:  # a saját kliens OAuth munkamenetéhez nincs eszköz
                label = clients.get(entry.client_id) or entry.cimd_client_id  # type: ignore[arg-type]
            item["name"], item["platform"] = label, platform
            result["devices"].append(item)
    return result


def _forget_devices(user_id: UUID, keep_device_id: UUID | None, device_ids: set[UUID] | None) -> None:
    """A kiléptetett eszköz elveszti a megbízhatóságát, és nem kap több push üzenetet.

    `device_ids` None: a megtartotton kívül minden eszköz (a kötés nélküli push tokenek is).
    """
    Devices, Push = devices_model.Devices, push_tokens_model.PushTokens
    with SessionLocal() as db:
        devices = db.query(Devices).filter(Devices.user_id == user_id)
        pushes = db.query(Push).filter(Push.user_id == user_id)
        if device_ids is None:
            if keep_device_id is not None:
                devices = devices.filter(Devices.id != keep_device_id)
                pushes = pushes.filter(or_(Push.device_id.is_(None), Push.device_id != keep_device_id))
        else:
            targets = device_ids - ({keep_device_id} if keep_device_id else set())
            if not targets:
                return
            devices = devices.filter(Devices.id.in_(targets))
            pushes = pushes.filter(Push.device_id.in_(targets))
        devices.update({Devices.safe_device: False}, synchronize_session=False)
        pushes.update({Push.is_active: False}, synchronize_session=False)
        db.commit()


def end_refresh_family(family_id: UUID | None, refresh_id: str) -> None:
    """Rotációs lánc lezárása kijelentkeztetéskor. Az élő token `session_ended_at`-ot kap, így a
    későbbi beváltási kísérlet nem számít token-lopásnak."""
    with SessionLocal() as db:
        live = Refresh.family_id == family_id if family_id else Refresh.id == refresh_id
        db.query(Refresh).filter(live, ~Refresh.revoked).update(
            {Refresh.revoked: True, Refresh.session_ended_at: datetime.datetime.now(config.Timezone_OBJ)},
            synchronize_session=False)
        db.commit()
    revoke_family_tokens(family_id, refresh_id)


def _revoke_one(ip: str, actor_id: UUID, user_id: UUID, session_id: UUID, keep_device_id: UUID | None) -> None:
    entry = next((item for item in _active(user_id) if item.session_id == session_id), None)
    if entry is None:
        raise RecordNotFoundError(ip=ip, message="Nincs ilyen élő munkamenet.", extra={})
    if entry.refresh_id is not None:
        end_refresh_family(entry.family_id, entry.refresh_id)
    with SessionLocal() as db:
        db.query(Access).filter(Access.id == entry.access_id).update({Access.revoked: True},
                                                                   synchronize_session=False)
        audit.record(db, AuditAction.AUTH_SESSION_REVOKED, actor=actor_id, target=user_id, details={"count": 1})
        db.commit()
    if entry.device_id is not None:
        _forget_devices(user_id, keep_device_id, {entry.device_id})


def require_password(ip: str, user_id: UUID, password: str) -> None:
    """Friss hitelesítés érzékeny művelethez: egy ellopott access token önmagában ne legyen elég."""
    check_mfa_attempt(ip, user_id)
    with SessionLocal() as db:
        stored = db.query(user_model.User.password).filter(user_model.User.id == user_id).scalar()
    if stored is None or not passwordmanger.Check(stored, password):
        message = "Hibás jelszó."
        raise PermissionDeniedError(ip=ip, message=message, client_message=message, extra={})


def list_own(ip: str, bearer: str) -> dict[str, Any]:
    current = current_session(ip, bearer)
    return _describe(_active(current.user_id), current.session_id)


def revoke_own(ip: str, bearer: str, password: str, session_id: UUID) -> None:
    current = current_session(ip, bearer)
    require_password(ip, current.user_id, password)
    keep = current.device_id if session_id != current.session_id else None
    _revoke_one(ip, current.user_id, current.user_id, session_id, keep)


def revoke_all_own(ip: str, bearer: str, password: str, keep_current: bool) -> int:
    current = current_session(ip, bearer)
    require_password(ip, current.user_id, password)
    count = revoke_user_sessions(ip, current.user_id, keep_jti=current.jti if keep_current else None)
    _forget_devices(current.user_id, current.device_id if keep_current else None, None)
    return count


def generate_backup_codes(ip: str, bearer: str, password: str, totp: str) -> list[str]:
    user_id = current_session(ip, bearer).user_id
    require_password(ip, user_id, password)
    require_fresh_totp(ip, user_id, totp)  # csak hitelesítő appos 2FA mellett van értelme
    return backup_codes.generate(user_id)


def _require_target(ip: str, actor_id: UUID, user_id: UUID) -> None:
    with SessionLocal() as db:
        if db.query(user_model.User.id).filter(user_model.User.id == user_id).first() is None:
            raise UserNotFoundError(ip=ip, message="A felhasználó nem található.", extra={})
    require_coverage(ip, actor_id, user_id=user_id)


def list_for_admin(ip: str, actor_id: UUID, user_id: UUID, reason: str, code: str) -> dict[str, Any]:
    require_fresh_totp(ip, actor_id, code)
    _require_target(ip, actor_id, user_id)
    # a lista csak akkor adható ki, ha a megtekintés bekerült a naplóba
    audit.record_now(AuditAction.AUTH_SESSIONS_LISTED, actor=actor_id, target=user_id, details={"purpose": reason})
    return _describe(_active(user_id), None)


def revoke_for_admin(ip: str, actor_id: UUID, user_id: UUID, session_id: UUID | None, code: str) -> int:
    require_fresh_totp(ip, actor_id, code)
    _require_target(ip, actor_id, user_id)
    if session_id is None:
        count = revoke_user_sessions(ip, user_id)
        _forget_devices(user_id, None, None)
    else:
        _revoke_one(ip, actor_id, user_id, session_id, None)
        count = 1
    from services.user.admin_guard import notify_user  # késői import, mint a zárolásnál
    notify_user(ip, user_id, "Egy rendszergazda kiléptetett a fiókodból.")
    return count
