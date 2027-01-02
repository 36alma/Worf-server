"""Admin általi fiókmódosítás szabályai: az admin ne tudjon fiókot átvenni jelszó-, 2FA- vagy e-mail-cserével."""
import asyncio
import datetime
from uuid import UUID

from conf.notifiers.structures.auth.admin_account_change import AdminAccountChangeNotifier
from core import PermissionDeniedError, UserNotFoundError, config, logger
from db.session import SessionLocal
from models import user_model
from schemas.IN import UserEditProfileAdmin
from services.auth.token.session_revocation import revoke_user_sessions
from services.notifiers.Main.notifiers import Notifiers
from services.security.admin import require_fresh_totp
from services.permissions.coverage import (
    ACCOUNT_ADMIN_PERMISSION, ROOT_PERMISSION, require_coverage, user_permissions)
from services.user.utils.modify.user import ModifyUser
from utils.admin_cooldown import in_admin_cooldown

MFA_DISABLE_PERMISSION = "security.mfa.disable"


def notify_user(ip: str, user_id: UUID, change: str) -> None:
    """A fiókot érintő admin műveletről szóló értesítés."""
    try:
        message = AdminAccountChangeNotifier(receiver_user_id=user_id, change=change)
        asyncio.run(Notifiers(ip=ip, types=["mail", "push"], message_obj=message)())
    except Exception as exc:
        # Az értesítés hibája (pl. inaktív fiók) nem akadályozhatja a módosítást.
        logger.error(ip, {"event": "AdminChangeNotifyFailed", "error_type": type(exc).__name__},
                     "Az admin módosításról szóló értesítés nem küldhető el.")


class AdminAccountGuard:
    """Egy admin módosítási kérést vizsgál a célfiók jelenlegi állapota alapján.

    A `check()` minden tiltást még az első módosítás előtt érvényesít, így egy elutasított kérés semmit nem ír.
    """

    def __init__(self, ip: str, actor_id: UUID, user_id: UUID, request: UserEditProfileAdmin) -> None:
        self.ip = ip
        self.actor_id = actor_id
        self.user_id = user_id
        self.request = request
        with SessionLocal() as Session:
            target = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
            if target is None:
                raise UserNotFoundError(ip=ip, message="A felhasználó nem található.", extra={})
            self.email: str = target.email
            self.is_2fa_enable: bool = target.is_2fa_enable
            self.totp_type = target.totp_type
            self.mfa_disabled_by_admin_at = target.mfa_disabled_by_admin_at
            self.owner_confirmation_required_at = target.owner_confirmation_required_at
            self.admin_email_changed_at = target.admin_email_changed_at

    @property
    def other_user(self) -> bool:
        return self.actor_id != self.user_id

    @property
    def disables_mfa(self) -> bool:
        return self.request.is_2fa_enable is False and self.is_2fa_enable

    @property
    def changes_email(self) -> bool:
        return self.request.email is not None and str(self.request.email) != self.email

    @property
    def changes_password(self) -> bool:
        return self.request.password is not None

    def check(self, role_id: UUID | None = None) -> None:
        require_coverage(self.ip, self.actor_id, user_id=self.user_id, role_id=role_id)
        # a saját profil végpontja jelszót és kódot kér, az admin ág nem lehet kerülőút
        if not self.other_user and (self.changes_password or self.changes_email or self.disables_mfa):
            self._deny("A saját jelszavadat, e-mail-címedet és 2FA-dat a saját profilodban módosíthatod.")
        if self.disables_mfa and self.other_user:
            self._check_mfa_disable_right()
        if self.disables_mfa and ACCOUNT_ADMIN_PERMISSION in user_permissions(self.user_id):
            if ROOT_PERMISSION not in user_permissions(self.actor_id):
                self._deny("Fiókkezelő jogú felhasználó 2FA-ját csak root jogosultsággal lehet kikapcsolni.")
        if self.changes_email and (
                self.disables_mfa or self.changes_password or self.owner_confirmation_required_at is not None
                or in_admin_cooldown(self.mfa_disabled_by_admin_at)
                or in_admin_cooldown(self.admin_email_changed_at)):
            self._deny("Az e-mail-cím most nem módosítható: a fiókon nemrég admin módosítás történt, "
                       "vagy ugyanebben a kérésben a jelszó vagy a 2FA is változna.")
        if (self.other_user and (self.changes_password or self.disables_mfa)
                and in_admin_cooldown(self.admin_email_changed_at)):
            self._deny("Admin e-mail-csere után 72 óráig a jelszó és a 2FA adminként nem módosítható.")

    def _check_mfa_disable_right(self) -> None:
        """Más 2FA-jának kikapcsolása külön jogosultságot és friss hitelesítő kódot kér."""
        if MFA_DISABLE_PERMISSION not in user_permissions(self.actor_id):
            self._deny("A 2FA kikapcsolásához nincs jogosultságod.")
        if self.request.totp is None:
            self._deny("A 2FA kikapcsolásához add meg a saját aktuális hitelesítő kódodat (totp).")
        require_fresh_totp(self.ip, self.actor_id, str(self.request.totp))

    def require_owner_confirmation(self) -> None:
        """Zárolja a fiókot, amíg a tulajdonos az e-mailes linken új jelszót nem állít be."""
        if not self.other_user:
            return
        if config.MAIL_ENABLED is not True:
            # Levélküldés nélkül a zárat nem lehetne feloldani.
            logger.warning(self.ip, {"event": "OwnerConfirmationSkipped", "user_id": str(self.user_id)},
                           "A levélküldés ki van kapcsolva, a fiók nem került zárolásra.")
            return
        self._stamp("owner_confirmation_required_at")

    def record_email_change(self) -> None:
        if self.other_user:
            self._stamp("admin_email_changed_at")

    def _stamp(self, column: str) -> None:
        with SessionLocal() as Session:
            with Session.begin():
                Session.query(user_model.User).filter(user_model.User.id == self.user_id).update(
                    {column: datetime.datetime.now(config.Timezone_OBJ)}, synchronize_session=False)

    def rejected_fields(self) -> list[str]:
        """Az admin ágon nem engedett, de elküldött mezőkről szóló üzenetek."""
        messages: list[str] = []
        if self.request.is_2fa_enable and not self.is_2fa_enable:
            messages.append("A 2FA-t admin nem kapcsolhatja be, azt a felhasználó állítja be.")
        current_type = self.totp_type.value.lower() if self.totp_type else None
        if self.request.totp_type is not None and self.request.totp_type != current_type:
            messages.append("A 2FA típusát admin nem módosíthatja.")
        return messages

    def disable_mfa(self) -> str:
        """Kikapcsolja a 2FA-t, törli a titkot, kiléptet mindenhonnan és értesíti a felhasználót."""
        result = ModifyUser(
            ip=self.ip, user_id=self.user_id, is_2fa_enable=False, totp_type=None, totp_secret=None,
            mfa_disabled_by_admin_at=datetime.datetime.now(config.Timezone_OBJ))
        self.require_owner_confirmation()
        revoke_user_sessions(self.ip, self.user_id)
        self.notify("Egy rendszergazda kikapcsolta a fiókod kétfaktoros hitelesítését.")
        return str(result)

    def notify(self, change: str) -> None:
        """Értesítés a felhasználó jelenlegi címére; e-mail-cserénél a módosítás ELŐTT kell hívni."""
        notify_user(self.ip, self.user_id, change)

    def _deny(self, message: str) -> None:
        raise PermissionDeniedError(
            ip=self.ip, message=message, client_message=message,
            extra={"actor_id": str(self.actor_id), "user_id": str(self.user_id)})
