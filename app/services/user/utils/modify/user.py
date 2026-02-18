import datetime
from typing import Final
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import (
    AppError,
    DatabaseError,
    DatabaseRecordError,
    UserNotFoundError,
    ValidationError,
    config,
    logger,
    passwordmanger,
)
from db.session import SessionLocal
from models import user_model

_UNSET: Final = object()


class ModifyUser:
    """
    A user rekord tobb mezojenek modositasa egyetlen tranzakcioban.

    A hivas legalabb egy modositando mezot var.
    """

    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        username: str | object = _UNSET,
        email: str | object = _UNSET,
        full_name: str | None | object = _UNSET,
        password: str | object = _UNSET,
        is_active: bool | object = _UNSET,
        email_verified: bool | object = _UNSET,
        email_verified_at: datetime.datetime | None | object = _UNSET,
        role_id: UUID | None | object = _UNSET,
        is_2fa_enable: bool | object = _UNSET,
        totp_type: user_model.Totp_Type | str | None | object = _UNSET,
        totp_secret: str | None | object = _UNSET,
        telegram_id: int | None | object = _UNSET,
        totp_enable_at: datetime.datetime | None | object = _UNSET,
        last_login: datetime.datetime | None | object = _UNSET,
        created_at: datetime.datetime | object = _UNSET,
        modified_at: datetime.datetime | None | object = _UNSET,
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
        )

        if all(value is _UNSET for value in requested_values):
            raise AppError(
                ip=ip,
                message="A felhasznalo modositasahoz adj meg legalabb egy mezo erteket.",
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
                            message=f"(USER_ID:{user_id}) A felhasznalo nem talalhato.",
                        )

                    updates: list[str] = []

                    if username is not _UNSET and db_user.username != username:
                        db_user.username = str(username)
                        updates.append(f"username: {db_user.username}")

                    if email is not _UNSET and db_user.email != email:
                        db_user.email = str(email)
                        updates.append(f"email: {db_user.email}")

                    if full_name is not _UNSET and db_user.full_name != full_name:
                        db_user.full_name = full_name if full_name is None else str(full_name)
                        updates.append(f"full_name: {db_user.full_name}")

                    if password is not _UNSET:
                        if not isinstance(password, str) or not password.strip():
                            raise ValidationError(
                                ip=ip,
                                message="A 'password' mezo nem lehet ures.",
                            )
                        db_user.password = str(passwordmanger.Hasher(password))
                        updates.append("password: updated")

                    if is_active is not _UNSET and db_user.is_active != is_active:
                        db_user.is_active = bool(is_active)
                        updates.append(f"is_active: {db_user.is_active}")

                    if email_verified is not _UNSET and db_user.email_verified != email_verified:
                        db_user.email_verified = bool(email_verified)
                        updates.append(f"email_verified: {db_user.email_verified}")

                    if email_verified_at is not _UNSET:
                        if db_user.email_verified_at != email_verified_at:
                            db_user.email_verified_at = email_verified_at
                            updates.append(f"email_verified_at: {db_user.email_verified_at}")
                    elif email_verified is not _UNSET:
                        auto_email_verified_at = (
                            datetime.datetime.now(config.Timezone_OBJ)
                            if bool(email_verified)
                            else None
                        )
                        if db_user.email_verified_at != auto_email_verified_at:
                            db_user.email_verified_at = auto_email_verified_at
                            updates.append(f"email_verified_at: {db_user.email_verified_at}")

                    if role_id is not _UNSET and db_user.role_id != role_id:
                        db_user.role_id = role_id
                        updates.append(f"role_id: {db_user.role_id}")

                    if is_2fa_enable is not _UNSET and db_user.is_2fa_enable != is_2fa_enable:
                        db_user.is_2fa_enable = bool(is_2fa_enable)
                        updates.append(f"is_2fa_enable: {db_user.is_2fa_enable}")

                    if totp_type is not _UNSET:
                        normalized_totp_type = cls._normalize_totp_type(ip=ip, totp_type=totp_type)
                        if db_user.totp_type != normalized_totp_type:
                            db_user.totp_type = normalized_totp_type
                            updates.append(f"totp_type: {db_user.totp_type}")

                    if totp_secret is not _UNSET and db_user.totp_secret != totp_secret:
                        db_user.totp_secret = totp_secret
                        updates.append("totp_secret: updated")

                    if telegram_id is not _UNSET and db_user.telegram_id != telegram_id:
                        db_user.telegram_id = telegram_id
                        updates.append(f"telegram_id: {db_user.telegram_id}")

                    if totp_enable_at is not _UNSET:
                        if db_user.totp_enable_at != totp_enable_at:
                            db_user.totp_enable_at = totp_enable_at
                            updates.append(f"totp_enable_at: {db_user.totp_enable_at}")
                    elif is_2fa_enable is not _UNSET:
                        auto_totp_enable_at = (
                            datetime.datetime.now(config.Timezone_OBJ)
                            if bool(is_2fa_enable)
                            else None
                        )
                        if db_user.totp_enable_at != auto_totp_enable_at:
                            db_user.totp_enable_at = auto_totp_enable_at
                            updates.append(f"totp_enable_at: {db_user.totp_enable_at}")

                    if last_login is not _UNSET and db_user.last_login != last_login:
                        db_user.last_login = last_login
                        updates.append(f"last_login: {db_user.last_login}")

                    if created_at is not _UNSET and db_user.created_at != created_at:
                        db_user.created_at = created_at
                        updates.append(f"created_at: {db_user.created_at}")

                    if modified_at is not _UNSET:
                        if db_user.modified_at != modified_at:
                            db_user.modified_at = modified_at
                            updates.append(f"modified_at: {db_user.modified_at}")
                    elif updates:
                        auto_modified_at = datetime.datetime.now(config.Timezone_OBJ)
                        if db_user.modified_at != auto_modified_at:
                            db_user.modified_at = auto_modified_at
                            updates.append(f"modified_at: {db_user.modified_at}")

                    if not updates:
                        return "Nincs valtozas."

                    logger.info(
                        ip=ip,
                        e=f"(USER_ID:{user_id}) Felhasznalo modositva: {'; '.join(updates)}",
                    )
                    return " es ".join(updates)

            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(USER_ID:{user_id}) A felhasznalo modositasa sikertelen: "
                        f"integritasi hiba tortent. Reszletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(USER_ID:{user_id}) Varatlan adatbazishiba a felhasznalo "
                        f"modositasakor: {exc}"
                    ),
                )

    @staticmethod
    def _normalize_totp_type(
        ip: str,
        totp_type: user_model.Totp_Type | str | None,
    ) -> user_model.Totp_Type | None:
        if totp_type is None:
            return None
        if isinstance(totp_type, user_model.Totp_Type):
            return totp_type
        if isinstance(totp_type, str):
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
                ) from exc
        raise ValidationError(
            ip=ip,
            message="Ervenytelen 'totp_type' tipusa.",
        )
