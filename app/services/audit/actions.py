"""Az audit események központi listája. A kategória az akcióból következik, a hívó nem adja meg."""
from enum import Enum


class Category(str, Enum):
    SECURITY = "security"
    ADMIN = "admin"
    ACCESS_DENIED = "access_denied"


_S, _A, _D = Category.SECURITY, Category.ADMIN, Category.ACCESS_DENIED


class AuditAction(Enum):
    AUTH_REGISTER = ("auth.register", _S)
    AUTH_LOGIN = ("auth.login", _S)
    AUTH_MFA = ("auth.mfa", _S)
    AUTH_LOGOUT = ("auth.logout", _S)
    AUTH_PASSWORD_RESET_REQUESTED = ("auth.password_reset_requested", _S)
    AUTH_PASSWORD_RESET = ("auth.password_reset", _S)
    AUTH_VERIFICATION_SENT = ("auth.verification_sent", _S)
    AUTH_EMAIL_VERIFIED = ("auth.email_verified", _S)
    AUTH_REFRESH_REUSED = ("auth.refresh_reused", _S)
    AUTH_SESSION_REVOKED = ("auth.session_revoked", _S)
    ACCOUNT_PASSWORD_CHANGED = ("account.password_changed", _S)
    ACCOUNT_EMAIL_CHANGED = ("account.email_changed", _S)
    ACCOUNT_MFA_CHANGED = ("account.mfa_changed", _S)
    ACCOUNT_MFA_DISABLED_BY_ADMIN = ("account.mfa_disabled_by_admin", _S)
    ACCOUNT_LOCKED = ("account.locked", _S)
    ACCOUNT_UNLOCKED = ("account.unlocked", _S)
    ACCOUNT_BACKUP_CODES_GENERATED = ("account.backup_codes_generated", _S)
    ACCOUNT_BACKUP_CODE_USED = ("account.backup_code_used", _S)
    AUTH_SESSIONS_LISTED = ("auth.sessions_listed", _S)
    ACCOUNT_TELEGRAM_LINKED = ("account.telegram_linked", _S)
    ACCOUNT_TELEGRAM_UNLINKED = ("account.telegram_unlinked", _S)
    ACCOUNT_DEVICE_REGISTERED = ("account.device_registered", _S)
    ACCOUNT_DEVICE_DEACTIVATED = ("account.device_deactivated", _S)
    OAUTH_CONSENT_GRANTED = ("oauth.consent_granted", _S)
    OAUTH_CLIENT_REGISTERED = ("oauth.client_registered", _S)
    SHARE_LINK_ACCESSED = ("share_link.accessed", _S)
    IP_BANNED = ("ip.banned", _S)
    IP_UNBANNED = ("ip.unbanned", _S)

    USER_CREATED = ("user.created", _A)
    USER_MODIFIED = ("user.modified", _A)
    USER_DELETED = ("user.deleted", _A)
    GROUP_CREATED = ("group.created", _A)
    GROUP_MODIFIED = ("group.modified", _A)
    GROUP_DELETED = ("group.deleted", _A)
    GROUP_MEMBER_ADDED = ("group.member_added", _A)
    GROUP_MEMBER_REMOVED = ("group.member_removed", _A)
    GROUP_MEMBER_ROLE_CHANGED = ("group.member_role_changed", _A)
    GROUP_ROLE_CREATED = ("group.role_created", _A)
    GROUP_ROLE_MODIFIED = ("group.role_modified", _A)
    GROUP_ROLE_DELETED = ("group.role_deleted", _A)
    GROUP_PERMISSIONS_CHANGED = ("group.permissions_changed", _A)
    GROUP_REVIEW_SETTINGS_CHANGED = ("group.review_settings_changed", _A)
    SHARE_GRANTED = ("share.granted", _A)
    SHARE_REVOKED = ("share.revoked", _A)
    SHARE_LINK_CREATED = ("share_link.created", _A)
    SHARE_LINK_REVOKED = ("share_link.revoked", _A)
    FILE_PURGED = ("file.purged", _A)
    FOLDER_PURGED = ("folder.purged", _A)
    POST_PURGED = ("post.purged", _A)
    MINUTES_PURGED = ("minutes.purged", _A)
    MINUTES_EXPORTED = ("minutes.exported", _A)
    ROLE_PERMISSIONS_CHANGED = ("role.permissions_changed", _A)
    STORAGE_LIMIT_CHANGED = ("storage.limit_changed", _A)
    AUDIT_READ = ("audit.read", _A)
    OAUTH_CLIENT_REVOKED = ("oauth.client_revoked", _A)
    OAUTH_CIMD_CLIENT_DENIED = ("oauth.cimd_client_denied", _A)
    OAUTH_CIMD_CLIENT_UNDENIED = ("oauth.cimd_client_undenied", _A)
    AUDIT_ALIAS_LOOKUP = ("audit.alias_lookup", _A)
    SYSTEM_STARTED = ("system.started", _A)
    SYSTEM_MIGRATED = ("system.migrated", _A)
    GDPR_EXPORT_REQUESTED = ("gdpr.export_requested", _A)

    ACCESS_DENIED = ("access.denied", _D)
    ACCESS_RATE_LIMITED = ("access.rate_limited", _D)

    def __init__(self, code: str, category: Category) -> None:
        self.code = code
        self.category = category


class Reason(str, Enum):
    WRONG_PASSWORD = "wrong_password"
    UNKNOWN_ACCOUNT = "unknown_account"
    INACTIVE_ACCOUNT = "inactive_account"
    OWNER_CONFIRMATION_REQUIRED = "owner_confirmation_required"
    WRONG_CODE = "wrong_code"
    ADMIN_CHANGE = "admin_change"
    ADMIN_COOLDOWN = "admin_cooldown"
    MISSING_PERMISSION = "missing_permission"
    INSUFFICIENT_SCOPE = "insufficient_scope"
    RATE_LIMIT = "rate_limit"
    ACCOUNT_LOCKED = "account_locked"


# A `details` mezőben engedélyezett kulcsok: kód, kapcsoló, darabszám. Személyes adat és szabad szöveg nem.
ALLOWED_DETAILS = frozenset({
    "permission", "method", "role_id", "share_type", "limit_bytes", "endpoint", "count",
    "app_debug", "open_register", "resource_id", "resource_type", "purpose", "revision",
})
