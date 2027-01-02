from services.audit import context as audit_context
from services.audit import writer as audit
from services.audit.actions import AuditAction
import asyncio
import datetime
from typing import Any, Callable, Final, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from core import (
    AppError,
    DatabaseError,
    DatabaseRecordError,
    PermissionDeniedError,
    UserNotFoundError,
    ValidationError,
    config,
    logger,
)
from conf.notifiers.structures.auth.telegram_connected import TelegramConnectedNotifier
from conf.notifiers.structures.auth.telegram_disconnected import TelegramDisconnectedNotifier
from db.session import SessionLocal
from models import user_model
from services.notifiers.Main.notifiers import Notifiers
from services.security import account_notices, email_revert
from utils.admin_cooldown import in_admin_cooldown


class _UnsetType:
    """Sentinel type used to represent omitted optional parameters."""


_UNSET: Final[_UnsetType] = _UnsetType()

# Admin általi 2FA-kikapcsolás után ennyi ideig az e-mail-cím nem módosítható.


_SIMPLE_FIELDS: list[tuple[str, Callable[[Any], Any], Callable[[Any], str]]] = [
    ("username", lambda v: str(v), lambda v: f"username: {v}"),
    ("email", lambda v: str(v), lambda v: f"email: {v}"),
    ("full_name", lambda v: v if v is None else str(v), lambda v: f"full_name: {v}"),
    ("is_active", lambda v: bool(v), lambda v: f"is_active: {v}"),
    ("email_verified", lambda v: bool(v), lambda v: f"email_verified: {v}"),
    ("role_id", lambda v: cast("UUID | None", v), lambda v: f"role_id: {v}"),
    ("is_2fa_enable", lambda v: bool(v), lambda v: f"is_2fa_enable: {v}"),
    ("mfa_disabled_by_admin_at", lambda v: cast("datetime.datetime | None", v), lambda v: f"mfa_disabled_by_admin_at: {v}"),
    ("totp_secret", lambda v: cast("str | None", v), lambda v: "totp_secret: updated"),
    ("telegram_id", lambda v: cast("int | None", v), lambda v: f"telegram_id: {v}"),
    ("last_login", lambda v: cast("datetime.datetime | None", v), lambda v: f"last_login: {v}"),
    ("created_at", lambda v: cast("datetime.datetime", v), lambda v: f"created_at: {v}"),
]


class ModifyUser:
    """
    Felhasznalo rekord modositasa egyetlen tranzakcioban.

    Pelda:
        result = ModifyUser(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            email="uj.email@example.com",
            is_active=True,
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        username (str | _UNSET): Uj felhasznalonev.
        email (str | _UNSET): Uj email cim.
        full_name (str | None | _UNSET): Uj teljes nev vagy None.
        password (str | _UNSET): Uj jelszo hash formaban.
        is_active (bool | _UNSET): Aktiv allapot.
        email_verified (bool | _UNSET): Email megerositesi allapot.
        email_verified_at (datetime | None | _UNSET): Megerosites ideje.
        role_id (UUID | None | _UNSET): Szerepkor azonosito.
        is_2fa_enable (bool | _UNSET): Ketfaktoros hitelesites allapot.
        totp_type (Totp_Type | str | None | _UNSET): 2FA tipus.
        totp_secret (str | None | _UNSET): TOTP titok.
        telegram_id (int | None | _UNSET): Telegram azonosito.
        totp_enable_at (datetime | None | _UNSET): 2FA bekapcsolas ideje.
        last_login (datetime | None | _UNSET): Utolso belepes ideje.
        created_at (datetime | _UNSET): Letrehozas ideje.
        modified_at (datetime | None | _UNSET): Modositas ideje.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        AppError: ha egyetlen modositando mezot sem adsz meg.
        UserNotFoundError: ha a felhasznalo nem letezik.
        ValidationError: ervenytelen password vagy totp_type eseten.
        DatabaseRecordError: integritasi hiba eseten.
        DatabaseError: varatlan adatbazishiba eseten.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        user_id: UUID,
        username: str | _UnsetType = _UNSET,
        email: str | _UnsetType = _UNSET,
        full_name: str | None | _UnsetType = _UNSET,
        password: str | _UnsetType = _UNSET,
        is_active: bool | _UnsetType = _UNSET,
        email_verified: bool | _UnsetType = _UNSET,
        email_verified_at: datetime.datetime | None | _UnsetType = _UNSET,
        role_id: UUID | None | _UnsetType = _UNSET,
        is_2fa_enable: bool | _UnsetType = _UNSET,
        totp_type: user_model.Totp_Type | str | None | _UnsetType = _UNSET,
        totp_secret: str | None | _UnsetType = _UNSET,
        telegram_id: int | None | _UnsetType = _UNSET,
        totp_enable_at: datetime.datetime | None | _UnsetType = _UNSET,
        last_login: datetime.datetime | None | _UnsetType = _UNSET,
        created_at: datetime.datetime | _UnsetType = _UNSET,
        modified_at: datetime.datetime | None | _UnsetType = _UNSET,
        mfa_disabled_by_admin_at: datetime.datetime | None | _UnsetType = _UNSET,
    ) -> str:
        requested_values = (
            username,
            email,
            full_name,
            password,
            is_active,
            email_verified,
            email_verified_at,
            role_id,
            is_2fa_enable,
            totp_type,
            totp_secret,
            telegram_id,
            totp_enable_at,
            last_login,
            created_at,
            modified_at,
            mfa_disabled_by_admin_at,
        )

        if all(value is _UNSET for value in requested_values):
            raise AppError(
                ip=ip,
                message="A felhasznalo modositasahoz adj meg legalabb egy mezo erteket.",
                extra={},
            )

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.id == user_id)
                        .first()
                    )
                    if db_user is None:
                        raise UserNotFoundError(
                            ip=ip,
                            message="A felhasznalo nem talalhato.",
                            extra={"user_id": str(user_id)},
                        )

                    cls._check_email_lock(ip, db_user, email)
                    cls._check_email_held(ip, Session, db_user, email)

                    updates: list[str] = []

                    old_telegram_id = db_user.telegram_id
                    old_email = db_user.email

                    simple_field_values: dict[str, object] = {
                        "username": username,
                        "email": email,
                        "full_name": full_name,
                        "is_active": is_active,
                        "email_verified": email_verified,
                        "role_id": role_id,
                        "is_2fa_enable": is_2fa_enable,
                        "mfa_disabled_by_admin_at": mfa_disabled_by_admin_at,
                        "totp_secret": totp_secret,
                        "telegram_id": telegram_id,
                        "last_login": last_login,
                        "created_at": created_at,
                    }

                    cls._process_simple_fields(db_user, simple_field_values, updates)

                    cls._handle_password(ip, db_user, password, updates)

                    cls._handle_email_verified_at(db_user, email_verified_at, email_verified, updates)

                    cls._handle_totp_type(ip, db_user, totp_type, updates)

                    cls._handle_totp_enable_at(db_user, totp_enable_at, is_2fa_enable, updates)

                    cls._handle_modified_at(db_user, modified_at, updates)

                    if not updates:
                        return "Nincs valtozas."

                    logger.info(
                        ip,
                        {"changes": [update.split(":", 1)[0] for update in updates], "user_id": str(user_id), "updates": [str(x) for x in updates]},
                        "Felhasznalo modositva.",
                    )

                    cls._audit(Session, db_user, updates)
                    account_notices.credential_changes(
                        Session, ip, db_user, {update.split(":", 1)[0] for update in updates}, old_email)
                    new_telegram_id = db_user.telegram_id
                    if old_telegram_id != new_telegram_id:
                        if old_telegram_id is None and new_telegram_id is not None:
                            notifier = TelegramConnectedNotifier(receiver_user_id=user_id)
                            _notifiers = Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)
                            asyncio.run(_notifiers())
                        elif old_telegram_id is not None and new_telegram_id is None:
                            notifier = TelegramDisconnectedNotifier(receiver_user_id=user_id)
                            _notifiers = Notifiers(ip=ip, types=["mail", "push"], message_obj=notifier)
                            asyncio.run(_notifiers())

                    return " es ".join(updates)

            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A felhasznalo modositasa sikertelen: integritasi hiba tortent.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Varatlan adatbazishiba a felhasznalo modositasakor.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )

    @staticmethod
    def _audit(db: Session, db_user: user_model.User, updates: list[str]) -> None:
        """A változott mezőkből (értékek nélkül) állítja elő az eseményeket."""
        changed = {update.split(":", 1)[0] for update in updates} - {"modified_at", "last_login"}
        if not changed:
            return
        user_id = db_user.id
        if "password" in changed:
            audit.record_defensive(db, AuditAction.ACCOUNT_PASSWORD_CHANGED, target=user_id)
        if "email" in changed:
            audit.record(db, AuditAction.ACCOUNT_EMAIL_CHANGED, target=user_id)
        if "mfa_disabled_by_admin_at" in changed and db_user.mfa_disabled_by_admin_at is not None:
            audit.record(db, AuditAction.ACCOUNT_MFA_DISABLED_BY_ADMIN, target=user_id)
        elif changed & {"is_2fa_enable", "totp_type", "totp_secret"}:
            audit.record(db, AuditAction.ACCOUNT_MFA_CHANGED, target=user_id)
        if "telegram_id" in changed:
            action = (AuditAction.ACCOUNT_TELEGRAM_LINKED if db_user.telegram_id is not None
                      else AuditAction.ACCOUNT_TELEGRAM_UNLINKED)
            audit.record(db, action, target=user_id)
        current = audit_context.current()
        if current is None or current.actor_id != user_id:
            audit.record(db, AuditAction.USER_MODIFIED, target=user_id, changed_fields=changed)

    @staticmethod
    def _check_email_lock(ip: str, db_user: user_model.User, email: str | _UnsetType) -> None:
        if email is _UNSET or db_user.email == str(email):
            return
        if in_admin_cooldown(db_user.mfa_disabled_by_admin_at):
            raise PermissionDeniedError(
                ip=ip,
                message="E-mail-csere elutasítva: a 2FA-t nemrég admin kapcsolta ki.",
                extra={"user_id": str(db_user.id)},
                client_message="A 2FA admin általi kikapcsolása után 72 óráig az e-mail-cím nem módosítható.",
            )

    @staticmethod
    def _check_email_held(ip: str, db: Session, db_user: user_model.User, email: str | _UnsetType) -> None:
        if email is _UNSET or db_user.email == str(email):
            return
        if email_revert.holder(db, str(email)) not in (None, db_user.id):
            raise ValidationError(ip=ip, message="Az e-mail-cím most nem foglalható el.", extra={})

    @staticmethod
    def _process_simple_fields(db_user, simple_field_values: dict[str, object], updates: list[str]) -> None:
        for field_name, converter, formatter in _SIMPLE_FIELDS:
            value = simple_field_values[field_name]
            if value is not _UNSET and getattr(db_user, field_name) != value:
                converted = converter(value)
                setattr(db_user, field_name, converted)
                updates.append(formatter(converted))

    @staticmethod
    def _handle_password(ip: str, db_user, password: str | _UnsetType, updates: list[str]) -> None:
        if password is not _UNSET:
            if not isinstance(password, str) or not password.strip():
                raise ValidationError(
                    ip=ip,
                    message="A 'password' mezo nem lehet ures.",
                    extra={},
                )
            db_user.password = str(password)
            updates.append("password: updated")

    @staticmethod
    def _handle_totp_type(ip: str, db_user, totp_type: user_model.Totp_Type | str | None | _UnsetType, updates: list[str]) -> None:
        if totp_type is not _UNSET:
            normalized_totp_type = ModifyUser._normalize_totp_type(
                ip=ip,
                totp_type=cast("user_model.Totp_Type | str | None", totp_type),
            )
            if db_user.totp_type != normalized_totp_type:
                db_user.totp_type = normalized_totp_type
                updates.append(f"totp_type: {db_user.totp_type}")

    @staticmethod
    def _handle_email_verified_at(db_user, email_verified_at: datetime.datetime | None | _UnsetType, email_verified: bool | _UnsetType, updates: list[str]) -> None:
        if email_verified_at is not _UNSET:
            ModifyUser._apply_email_verified_at(db_user, cast("datetime.datetime | None", email_verified_at), updates)
        elif email_verified is not _UNSET:
            ModifyUser._auto_derive_email_verified_at(db_user, cast(bool, email_verified), updates)

    @staticmethod
    def _handle_totp_enable_at(db_user, totp_enable_at: datetime.datetime | None | _UnsetType, is_2fa_enable: bool | _UnsetType, updates: list[str]) -> None:
        if totp_enable_at is not _UNSET:
            ModifyUser._apply_totp_enable_at(db_user, cast("datetime.datetime | None", totp_enable_at), updates)
        elif is_2fa_enable is not _UNSET:
            ModifyUser._auto_derive_totp_enable_at(db_user, cast(bool, is_2fa_enable), updates)

    @staticmethod
    def _handle_modified_at(db_user, modified_at: datetime.datetime | None | _UnsetType, updates: list[str]) -> None:
        if modified_at is not _UNSET:
            ModifyUser._apply_modified_at(db_user, cast("datetime.datetime | None", modified_at), updates)
        elif updates:
            ModifyUser._auto_derive_modified_at(db_user, updates)

    @staticmethod
    def _apply_email_verified_at(db_user, value: datetime.datetime | None, updates: list[str]) -> None:
        if db_user.email_verified_at != value:
            db_user.email_verified_at = value
            updates.append(f"email_verified_at: {db_user.email_verified_at}")

    @staticmethod
    def _auto_derive_email_verified_at(db_user, email_verified: bool, updates: list[str]) -> None:
        auto = datetime.datetime.now(config.Timezone_OBJ) if email_verified else None
        if db_user.email_verified_at != auto:
            db_user.email_verified_at = auto
            updates.append(f"email_verified_at: {db_user.email_verified_at}")

    @staticmethod
    def _apply_totp_enable_at(db_user, value: datetime.datetime | None, updates: list[str]) -> None:
        if db_user.totp_enable_at != value:
            db_user.totp_enable_at = value
            updates.append(f"totp_enable_at: {db_user.totp_enable_at}")

    @staticmethod
    def _auto_derive_totp_enable_at(db_user, is_2fa_enable: bool, updates: list[str]) -> None:
        auto = datetime.datetime.now(config.Timezone_OBJ) if is_2fa_enable else None
        if db_user.totp_enable_at != auto:
            db_user.totp_enable_at = auto
            updates.append(f"totp_enable_at: {db_user.totp_enable_at}")

    @staticmethod
    def _apply_modified_at(db_user, value: datetime.datetime | None, updates: list[str]) -> None:
        if db_user.modified_at != value:
            db_user.modified_at = value
            updates.append(f"modified_at: {db_user.modified_at}")

    @staticmethod
    def _auto_derive_modified_at(db_user, updates: list[str]) -> None:
        auto = datetime.datetime.now(config.Timezone_OBJ)
        if db_user.modified_at != auto:
            db_user.modified_at = auto
            updates.append(f"modified_at: {db_user.modified_at}")

    @staticmethod
    def _normalize_totp_type(
        ip: str,
        totp_type: user_model.Totp_Type | str | None,
    ) -> user_model.Totp_Type | None:
        if totp_type is None:
            return None
        if isinstance(totp_type, user_model.Totp_Type):
            return totp_type
        normalized = totp_type.strip().upper()
        try:
            return user_model.Totp_Type(normalized)
        except ValueError as exc:
            raise ValidationError(
                ip=ip,
                message=(
                    "Ervenytelen 'totp_type' ertek. Hasznalhato ertekek: "
                    "'totp' vagy 'email'."
                ),
                extra={},
            ) from exc
