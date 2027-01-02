from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import and_

from services.user.utils.get.all_user_id import GetAllUserID
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_role_name import GetUserRoleName
from services.user.utils.get.user_email import GetUserEmail
from services.user.utils.modify.user_username import ModifyUserUsername
from services.user.utils.modify.user_email import ModifyUserEmail
from services.user.utils.modify.user_fullname import ModifyUserFullName
from services.user.utils.modify.user_telegram_id import ModifyUserTelegramID
from services.user.utils.modify.user_password import ModifyUserPassword
from services.user.utils.modify.user_is_active import ModifyUserIsActive
from services.user.utils.modify.user_email_verified import ModifyUserEmailVerified
from services.user.utils.modify.user_role_id import ModifyUserRoleID
from services.auth.auth_utils import PasswordPolicy
from services.user.utils.delete.user import DeleteUser as DeleteUserUtils
from services.user.utils.create.user import CreateUser as CreateUserUtils
from services.role.roleid import RoleID
from services.role.utils.checkroleexits import CheckRoleExits
from utils.checkuseridexists import CheckUserIdExists
from services.auth.token.access import AccessTokenUserID
from services.auth.token.session_revocation import revoke_user_sessions
from services.auth.auth_utils.jwttokendecoded import JWTTokenDecoded
from core import (
    AuthenticationError,
    RecordNotFoundError,
    passwordmanger,
    UserNotFoundError,
    logger
)
from schemas.IN import UserEditProfileAdmin, GetUserEditProfilAdmin, UserEditProfil, GetUserProfil, GetUserPermission, DeleteUser, CreateUserAdmin
from services.user.utils.get.all_parameter import GetUserAllParameter
from services.user.utils.get.user_is_active import GetUserIsActive
from services.auth.MFA import self_service
from schemas.JSON import UserProfil
from services.role.utils.getrolename import GetRoleName
from services.permissions.utils.getuserroleid import GetUserRoleID
from db.session import SessionLocal
from models import permission_model, role_permission_model
from services.notifiers import Notifiers
from services.user.admin_guard import AdminAccountGuard
from services.permissions.coverage import require_coverage
from conf.notifiers.structures import AdminRegisterNotifier
import asyncio

class User():
    @classmethod
    def getalluseradminpanel(cls, ip: str, limit: int):
        """Public API: visszaadja az admin panel felhasználó listáját."""
        result: list[dict[str, str | UUID | None | bool]] = []
        effective_limit = min(limit or 20, 200)
        user_ids: list[UUID] = GetAllUserID(ip=ip, limit=effective_limit)
        if user_ids:
            for user_id in user_ids:
                id = UserID().encode(user_id=user_id)
                fullname = GetUserFullName(ip=ip, user_id=user_id)
                rolename: str | None
                try:
                    rolename = GetUserRoleName(ip=ip, user_id=user_id)
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise
                    rolename = None
                email = GetUserEmail(ip=ip, user_id=user_id)
                userisactive = GetUserIsActive(ip=ip,user_id=user_id)
                result.append({"id": id, "fullname": fullname,
                              "role_name": rolename, "email": email,"active":userisactive})
            return result
        else:
            raise RecordNotFoundError(
                ip=ip,
                message="Nincs elérhető felhasználó az admin panel listához.",
                extra={},
            )

    @classmethod
    def postadminedituserprofil(cls, ip: str, user: UserEditProfileAdmin):
        en_user_id = user.user_id
        user_id = UserID().decode(en_user_id)
        result: list[str] = []
        if not CheckUserIdExists(user_id=user_id, ip=ip):
            raise UserNotFoundError(ip=ip, message="A felhasználó nem található.", extra={})

        guard = AdminAccountGuard(ip, AccessTokenUserID(ip=ip, access_token=user.Bearer), user_id, user)
        role_id = RoleID().decode(user.role_id) if user.role_id is not None else None
        guard.check(role_id)
        result.extend(guard.rejected_fields())
        if guard.changes_email:
            guard.notify("Egy rendszergazda az e-mail-címed módosítását kezdeményezte.")

        # A 2FA-mezők szándékosan hiányoznak: admin csak kikapcsolni tud, azt a guard végzi.
        _HANDLERS_ADMIN = [
            ("username", ModifyUserUsername),
            ("email", ModifyUserEmail),
            ("full_name", ModifyUserFullName),
            ("telegram_id", ModifyUserTelegramID),
            ("is_active", ModifyUserIsActive),
            ("email_verified", ModifyUserEmailVerified),
        ]
        for field_name, handler_cls in _HANDLERS_ADMIN:
            value = getattr(user, field_name, None)
            if value is not None:
                result.append(handler_cls(ip=ip, user_id=user_id, **{field_name: value}))
        if guard.changes_email:
            guard.record_email_change()

        if guard.disables_mfa:
            result.append(guard.disable_mfa())

        if user.password is not None:
            result.append(cls._apply_admin_password(ip, user_id, user.password, guard))

        if role_id is not None:
            if CheckRoleExits(ip=ip, role_id=role_id):
                result.append(ModifyUserRoleID(ip=ip, user_id=user_id, role_id=role_id))
            else:
                result.append("A megadott szerepkör nem létezik.")

        return result

    @classmethod
    def _apply_admin_password(cls, ip: str, user_id: UUID, password: str, guard: AdminAccountGuard) -> object:
        password_policy_result = cls._password_policy(password)
        if password_policy_result is not True:
            logger.warning(
                ip,
                {"event": "AdminPasswordPolicyViolation", "user_id": str(user_id), "password_policy_result": str(password_policy_result)},
                "A jelszó nem felel meg a jelszó szabályzatnak.",
            )
            return "A jelszó nem felel meg a jelszó szabályzatnak."

        # Előbb a zár: ha a jelszóírás után bármi elhasal, a fiók akkor sem marad nyitva.
        guard.require_owner_confirmation()
        modified = ModifyUserPassword(ip=ip, user_id=user_id, password=passwordmanger.Hasher(password))
        revoke_user_sessions(ip, user_id)
        if guard.other_user:
            guard.notify("Egy rendszergazda megváltoztatta a jelszavadat. "
                         "Belépéskor e-mailben új jelszót kell beállítanod.")
        return modified

    @classmethod
    def _password_policy(cls, password: str) -> bool | list[str]:
        password_result = PasswordPolicy(password)
        if password_result == []:
            return True
        else:
            return password_result

    @classmethod
    def _authorize_sensitive_change(cls, ip: str, user_id: UUID, user: UserEditProfil) -> str | None:
        """Jelszó-, e-mail- és 2FA-módosítás feltételei; még az első írás előtt. Visszatérés: a 2FA-változás."""
        mfa_change = self_service.requested_change(ip, user_id, user.is_2fa_enable, user.totp_type)
        needs_factor = mfa_change is not None or self_service.changes_email(user_id, user.email)
        if needs_factor or user.newpassword is not None:
            self_service.require_password(ip, user_id, user.current_password)
        # Ami az új faktor előkészítését megakadályozná, az itt derüljön ki, ne félig mentett profil után.
        self_service.require_mail(ip, user_id, mfa_change)
        if needs_factor:
            self_service.require_current_factor(ip, user_id, user.code)
        self_service.reserve_send(ip, user_id, mfa_change)
        return mfa_change

    @classmethod
    def _revoke_other_sessions(cls, ip: str, user_id: UUID, bearer: str | None) -> None:
        payload = JWTTokenDecoded(ip=ip, token=bearer) if bearer else None
        revoke_user_sessions(ip, user_id, keep_jti=payload["jti"] if payload else None)

    @classmethod
    def _handle_password_change(cls, ip: str, user_id: UUID, user) -> list | dict | None:
        bearer = getattr(user, "Bearer", None)
        if (user.newpassword is None) ^ (user.newpassword_rep is None):
            logger.warning(
                ip,
                {"event": "PasswordChangeIncomplete", "user_id": str(user_id)},
                "Hianyos jelszocsere kerelem: newpassword es newpassword_rep egyutt kotelezo.",
            )
            return {"message": "A jelszocserehez mindket mezo kotelezo."}

        if user.newpassword is not None and user.newpassword_rep is not None:
            new_password = user.newpassword
            new_password_rep = user.newpassword_rep
            if new_password == new_password_rep:
                new_password_policy_result = cls._password_policy(new_password)
                new_password_rep_policy_result = cls._password_policy(new_password_rep)
                if new_password_policy_result and new_password_rep_policy_result is True:
                    password_modified = ModifyUserPassword(
                        ip=ip,
                        user_id=user_id,
                        password=passwordmanger.Hasher(new_password))
                    # A többi munkamenet megszűnik, a jelszót cserélő saját munkamenet marad.
                    cls._revoke_other_sessions(ip, user_id, bearer)
                    return [password_modified]
                else:
                    logger.warning(
                        ip,
                        {"event": "PasswordPolicyViolation", "user_id": str(user_id), "new_password_policy_result": str(new_password_policy_result), "new_password_rep_policy_result": str(new_password_rep_policy_result)},
                        "A jelszo nem felel meg a jelszo szabalyzatnak.",
                    )
                    return ["A jelszo nem felel meg a jelszo szabalyzatnak."]
            else:
                logger.auth(
                    ip,
                    {"event": "PasswordChange", "user_id": str(user_id)},
                    "A ket megadott uj jelszo nem egyezik.",
                )
                return {"message": "A ket megadott jelszo nem egyezik."}

        return None

    @classmethod
    def getadminedituserprofil(cls, ip: str, user: GetUserEditProfilAdmin):
        user_id = UserID().decode(user.user_id)
        return GetUserAllParameter(ip=ip, user_id=user_id)

    @classmethod
    def postedituserprofil(cls, ip: str, user: UserEditProfil):
        access_token = user.Bearer
        user_id = AccessTokenUserID(ip=ip, access_token=access_token)
        if not CheckUserIdExists(user_id=user_id, ip=ip):
            raise UserNotFoundError(
                ip=ip,
                message="A felhasznalo nem talalhato.",
                extra={"user_id": str(user_id)},
            )

        mfa_change = cls._authorize_sensitive_change(ip, user_id, user)
        result: list[str | dict[str, str]] = []
        _HANDLERS_SELF = [
            ("username", ModifyUserUsername),
            ("email", ModifyUserEmail),
            ("full_name", ModifyUserFullName),
            ("telegram_id", ModifyUserTelegramID),
        ]
        for field_name, handler_cls in _HANDLERS_SELF:
            value = getattr(user, field_name, None)
            if value is not None:
                result.append(handler_cls(ip=ip, user_id=user_id, **{field_name: value}))

        if mfa_change == self_service.DISABLE:
            result.append(self_service.disable(ip, user_id))
        elif mfa_change is not None:
            result.append(self_service.prepare(ip, user_id, mfa_change))

        password_result = cls._handle_password_change(ip=ip, user_id=user_id, user=user)
        if isinstance(password_result, dict):
            return password_result
        if isinstance(password_result, list):
            result.extend(password_result)

        return result

    @classmethod
    def getedituserprofil(cls, ip: str, user: GetUserProfil):
        access_token = user.Bearer
        user_id = AccessTokenUserID(ip=ip, access_token=access_token)
        if not CheckUserIdExists(user_id=user_id, ip=ip):
            raise UserNotFoundError(
                ip=ip,
                message="A felhasznalo nem talalhato.",
                extra={"user_id": str(user_id)},
            )

        user_parameter = GetUserAllParameter(ip=ip, user_id=user_id)
        if user_parameter:
            rolename = GetRoleName(ip=ip, role_id=RoleID().decode(user_parameter.role_id))
            return UserProfil(
                username=user_parameter.username,
                email=user_parameter.email,
                full_name=user_parameter.full_name,
                is_2fa_enable=user_parameter.is_2fa_enable,
                email_verified=user_parameter.email_verified,
                created_at=user_parameter.created_at,
                is_active=user_parameter.is_active,
                role_name=rolename,
                totp_type=user_parameter.totp_type,
                telegram_id=user_parameter.telegram_id,
                last_login=user_parameter.last_login,
            ).to_dict()

    @classmethod
    def getuserpermission(cls, ip: str, user: GetUserPermission) -> dict[str, bool]:
        access_token = user.Bearer
        user_id = AccessTokenUserID(ip=ip, access_token=access_token)
        if not CheckUserIdExists(user_id=user_id, ip=ip):
            raise UserNotFoundError(
                ip=ip,
                message="A felhasznalo nem talalhato.",
                extra={"user_id": str(user_id)},
            )

        user_role_id = GetUserRoleID(ip=ip, user_id=user_id)

        with SessionLocal() as Session:
            db_permissions = (
                Session.query(
                    permission_model.Permission.name,
                    role_permission_model.RolePermission.id,
                )
                .outerjoin(
                    role_permission_model.RolePermission,
                    and_(
                        role_permission_model.RolePermission.permission_id
                        == permission_model.Permission.id,
                        role_permission_model.RolePermission.role_id == user_role_id,
                    ),
                )
                .all()
            )

        return {permission_name: role_permission_id is not None for permission_name,
                role_permission_id in db_permissions}

    @classmethod
    def deleteuser(cls, ip: str, user: DeleteUser):
        """
        Felhasználó törlése admin végpontról érkező titkosított azonosító alapján.

        Args:
            ip (str): A hívó IP címe.
            user (DeleteUser): Bearer tokent és titkosított `user_id` mezőt tartalmazó kérés.

        Returns:
            Literal[True] | None:
                - `True`, ha a felhasználó sikeresen törölve lett.

        Raises:
            ValidationError: Ha a `user_id` dekódolása sikertelen.
            RecordNotFoundError: Ha a felhasználó nem létezik.
            DatabaseError: Ha a törlés során adatbázishiba történik.
        """
        user_id = UserID().decode(user.user_id)
        require_coverage(ip, AccessTokenUserID(ip=ip, access_token=user.Bearer), user_id=user_id)
        return DeleteUserUtils(ip=ip, user_id=user_id)

    @classmethod
    def createuseradmin(cls, ip: str, user: CreateUserAdmin):
        role_id = None
        if user.role_id is not None:
            role_id = RoleID().decode(user.role_id)
            if not CheckRoleExits(ip=ip, role_id=role_id):
                raise RecordNotFoundError(
                    ip=ip,
                    message="A megadott szerepkor nem letezik.",
                    extra={"role_id": str(role_id)},
                )
            require_coverage(ip, AccessTokenUserID(ip=ip, access_token=user.Bearer), role_id=role_id)

        if user.full_name is None:
            raise AuthenticationError(
                ip=ip,
                message="A felhasznalo letrehozasahoz a teljes nev kotelezo.",
                extra={},
            )

        if not user.password:
            raise AuthenticationError(
                ip=ip,
                message="A felhasznalo letrehozasahoz a jelszo kotelezo.",
                extra={},
            )

        result = CreateUserUtils(
            ip=ip,
            fullname=user.full_name,
            email=str(user.email),
            password=user.password,
            role_id=role_id,
            is_active=True if user.is_active is None else user.is_active,
            email_verified=False if user.email_verified is None else user.email_verified,
        )

        asyncio.run(Notifiers(ip=ip, types=["mail"], message_obj=AdminRegisterNotifier(
            receiver_user_id=UUID(str(result["user_id"])),
            fullname=user.full_name,
            email=str(user.email),
            password=user.password,
        ))())

        return result
