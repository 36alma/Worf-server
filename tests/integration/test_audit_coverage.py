"""Minden módosító végpont vagy naplóz audit eseményt, vagy indokoltan kivétel.

Új végpontnál ez a teszt elbukik, amíg be nem sorolod: vedd fel az `AUDITED` listába (és hívd az
`audit.record`-ot a service rétegben), vagy a megfelelő kivétel-csoportba. A teszt a besorolást és azt
ellenőrzi, hogy az akciót a kód valahol tényleg írja; azt nem, hogy pont ez a végpont írja.
"""
import pathlib

from fastapi.routing import APIRoute

from services.audit.actions import AuditAction

APP_DIR = pathlib.Path(__file__).resolve().parents[2] / "app"

AUDITED = {
    "/v1/security/sessions/revoke": "AUTH_SESSION_REVOKED",
    "/v1/security/sessions/revoke-all": "AUTH_SESSION_REVOKED",
    "/v1/security/backup-codes/generate": "ACCOUNT_BACKUP_CODES_GENERATED",
    "/v1/security/mfa/confirm": "ACCOUNT_MFA_CHANGED",
    "/v1/security/admin/sessions": "AUTH_SESSIONS_LISTED",
    "/v1/security/admin/sessions/revoke": "AUTH_SESSION_REVOKED",
    "/v1/security/account/lock": "ACCOUNT_LOCKED",
    "/v1/security/account/unlock": "ACCOUNT_UNLOCKED",
    "/v1/security/ip/ban": "IP_BANNED",
    "/v1/security/ip/unban": "IP_UNBANNED",
    "/v1/audit/group": "AUDIT_READ",
    "/v1/auth/login": "AUTH_LOGIN",
    "/v1/auth/forget-password": "AUTH_PASSWORD_RESET_REQUESTED",
    "/v1/auth/reset-password": "AUTH_PASSWORD_RESET",
    "/v1/auth/token": "AUTH_REFRESH_REUSED",
    "/v1/auth/multi-factor-authentication": "AUTH_MFA",
    "/v1/auth/logout": "AUTH_LOGOUT",
    "/v1/auth/verify-email/{email_verification_token}": "AUTH_EMAIL_VERIFIED",
    "/v1/auth/send-email-verification": "AUTH_VERIFICATION_SENT",
    "/oauth/reset-password": "AUTH_PASSWORD_RESET",
    "/oauth/revert-email": "ACCOUNT_EMAIL_CHANGED",
    "/v1/security/gdpr/export-request": "GDPR_EXPORT_REQUESTED",
    "/oauth/token": "AUTH_REFRESH_REUSED",
    "/oauth/authorize/authenticate": "AUTH_LOGIN",
    "/oauth/authorize/register": "AUTH_REGISTER",
    "/oauth/authorize/forgot-password": "AUTH_PASSWORD_RESET_REQUESTED",
    "/oauth/authorize/verify-mfa": "AUTH_MFA",
    "/oauth/authorize/consent": "OAUTH_CONSENT_GRANTED",
    "/oauth/revoke": "AUTH_LOGOUT",
    "/oauth/security/login": "AUTH_LOGIN",
    "/oauth/security/verify": "AUTH_MFA",
    "/oauth/security/change": "ACCOUNT_MFA_CHANGED",
    "/oauth/security/confirm": "ACCOUNT_MFA_CHANGED",
    "/oauth/register": "OAUTH_CLIENT_REGISTERED",
    "/v1/oauth/admin/clients/revoke": "OAUTH_CLIENT_REVOKED",
    "/v1/oauth/admin/cimd-clients/deny": "OAUTH_CIMD_CLIENT_DENIED",
    "/v1/oauth/admin/cimd-clients/undeny": "OAUTH_CIMD_CLIENT_UNDENIED",
    "/v1/group/create": "GROUP_CREATED",
    "/v1/group/delete": "GROUP_DELETED",
    "/v1/group/modifygroupbase": "GROUP_MODIFIED",
    "/v1/group/create/add/usertogroup": "GROUP_MEMBER_ADDED",
    "/v1/group/delete/remove/userfromgroup": "GROUP_MEMBER_REMOVED",
    "/v1/group/member/role/modify": "GROUP_MEMBER_ROLE_CHANGED",
    "/v1/group/admin/member/role/add": "GROUP_MEMBER_ROLE_CHANGED",
    "/v1/group/admin/member/role/modify": "GROUP_MEMBER_ROLE_CHANGED",
    "/v1/group/admin/member/role/remove": "GROUP_MEMBER_ROLE_CHANGED",
    "/v1/group/role/create": "GROUP_ROLE_CREATED",
    "/v1/group/admin/role/create": "GROUP_ROLE_CREATED",
    "/v1/group/role/modify": "GROUP_ROLE_MODIFIED",
    "/v1/group/admin/role/modify": "GROUP_ROLE_MODIFIED",
    "/v1/group/role/delete": "GROUP_ROLE_DELETED",
    "/v1/group/admin/role/delete": "GROUP_ROLE_DELETED",
    "/v1/group/role/permission/set/fixed": "GROUP_PERMISSIONS_CHANGED",
    "/v1/group/admin/role/permission/set/fixed": "GROUP_PERMISSIONS_CHANGED",
    "/v1/group/post/review/settings/set": "GROUP_REVIEW_SETTINGS_CHANGED",
    "/v1/group/post/purge": "POST_PURGED",
    "/v1/global/post/purge": "POST_PURGED",
    "/v1/user/admin/editprofile": "USER_MODIFIED",
    "/v1/user/admin/create": "USER_CREATED",
    "/v1/user/editprofile": "ACCOUNT_PASSWORD_CHANGED",
    "/v1/user/admin/delete": "USER_DELETED",
    "/v1/mobil/register": "ACCOUNT_DEVICE_REGISTERED",
    "/v1/mobil/deactivate": "ACCOUNT_DEVICE_DEACTIVATED",
    "/v1/files/storage/limit/group": "STORAGE_LIMIT_CHANGED",
    "/v1/files/storage/limit/user": "STORAGE_LIMIT_CHANGED",
    "/v1/files/permanent-delete": "FILE_PURGED",
    "/v1/folders/permanent-delete": "FOLDER_PURGED",
    "/v1/files/share/group": "SHARE_GRANTED",
    "/v1/files/share/group/bulk": "SHARE_GRANTED",
    "/v1/files/share/group/revoke": "SHARE_REVOKED",
    "/v1/files/share/user": "SHARE_GRANTED",
    "/v1/files/share/user/revoke": "SHARE_REVOKED",
    "/v1/files/share/link/create": "SHARE_LINK_CREATED",
    "/v1/files/share/link/revoke": "SHARE_LINK_REVOKED",
    "/v1/folders/share/user": "SHARE_GRANTED",
    "/v1/folders/share/user/revoke": "SHARE_REVOKED",
    "/v1/folders/share/group": "SHARE_GRANTED",
    "/v1/folders/share/group/revoke": "SHARE_REVOKED",
    "/v1/minutes/export/pdf": "MINUTES_EXPORTED",
}

EXEMPT = {
    "csak olvas": """
        /v1/security/account/locks
        /v1/security/ip/bans
        /v1/security/sessions
        /v1/security/backup-codes/status
        /v1/dashboard/activity
        /v1/dashboard/summary
        /v1/files/audit/log
        /v1/files/list
        /v1/files/metadata
        /v1/files/share/group/list
        /v1/files/share/group/targets
        /v1/files/share/link/list
        /v1/files/share/user/list
        /v1/files/share/user/targets
        /v1/files/shared-with-me/list
        /v1/files/starred/list
        /v1/files/storage/usage
        /v1/folders/audit/log
        /v1/folders/list
        /v1/folders/metadata
        /v1/folders/share/group/list
        /v1/folders/share/group/targets
        /v1/folders/share/user/list
        /v1/folders/share/user/targets
        /v1/global/post/category/get
        /v1/global/post/comment/get
        /v1/global/post/get
        /v1/global/post/panel
        /v1/global/post/reaction/get
        /v1/global/post/readers
        /v1/global/post/review/pending
        /v1/global/post/revision/get
        /v1/global/post/revision/list
        /v1/global/post/tag/get
        /v1/global/post/trash
        /v1/global/post/unread-count
        /v1/group/admin/getusers
        /v1/group/admin/getusers/notingroup
        /v1/group/admin/permission/get/all
        /v1/group/admin/role/get
        /v1/group/calendar/event/attendance/get
        /v1/group/calendar/event/get
        /v1/group/calendar/event/invite/get
        /v1/group/calendar/event/participants/get
        /v1/group/calendar/event/rsvp/get
        /v1/group/calendar/get
        /v1/group/calendar/upcoming/all
        /v1/group/getgroup
        /v1/group/getgroups
        /v1/group/getusergroups
        /v1/group/getusers
        /v1/group/permission/get/all
        /v1/group/post/category/get
        /v1/group/post/comment/get
        /v1/group/post/get
        /v1/group/post/panel
        /v1/group/post/reaction/get
        /v1/group/post/readers
        /v1/group/post/review/pending
        /v1/group/post/review/settings/get
        /v1/group/post/revision/get
        /v1/group/post/revision/list
        /v1/group/post/tag/get
        /v1/group/post/trash
        /v1/group/post/unread-count
        /v1/group/role/get
        /v1/minutes/get
        /v1/minutes/list
        /v1/minutes/mentions/search-users
        /v1/minutes/minute-taker/candidates
        /v1/minutes/participant/calendar-candidates
        /v1/minutes/tag/list
        /v1/minutes/trash/list
        /v1/minutes/versions
        /v1/minutes/witness/candidates
        /v1/minutes/witness/pending
        /v1/minutes/witness/pending/all
        /v1/notification/inbox/count
        /v1/notification/inbox/list
        /v1/notification/preferences/get
        /v1/palette/list-commands
        /v1/poll/get
        /v1/poll/list
        /v1/role/edit
        /v1/search
        /v1/search/similar
        /v1/sprint/get
        /v1/sprint/list
        /v1/task/category/get
        /v1/task/comment/get
        /v1/task/get
        /v1/task/history/get
        /v1/task/panel
        /v1/task/panel/all
    """,
    "2FA kód küldése: maga a belépés vagy a módosítás naplózódik": """
        /oauth/authorize/resend-mfa
        /v1/security/mfa/email-code
        /oauth/security/send-code
    """,
    "a szavazás titkossága: nem naplózzuk": """
        /v1/vote/cast
        /v1/vote/token/issue
        /v1/vote/token/revoke
    """,
    "személyes nézet-állapot": """
        /v1/files/star
        /v1/files/unstar
        /v1/files/upload/start
        /v1/folders/star
        /v1/folders/unstar
        /v1/global/post/pin
        /v1/global/post/read
        /v1/group/post/pin
        /v1/group/post/read
        /v1/notification/inbox/action
        /v1/notification/inbox/archive
        /v1/notification/inbox/delete
        /v1/notification/inbox/read
        /v1/notification/preferences/reset
        /v1/notification/preferences/set
        /v1/sprint/start
    """,
    "tartalom- és fájlaktivitás: a terv szerint nem audit esemény": """
        /oauth/authorize/page
        /oauth/security/page
        /v1/files/copy
        /v1/files/delete
        /v1/files/download/request
        /v1/files/move
        /v1/files/rename
        /v1/files/restore
        /v1/files/shared-with-me/files
        /v1/files/upload/complete
        /v1/folders/copy
        /v1/folders/create
        /v1/folders/delete
        /v1/folders/move
        /v1/folders/rename
        /v1/folders/restore
        /v1/global/calendar/event/create
        /v1/global/calendar/event/delete
        /v1/global/calendar/event/modify
        /v1/global/post/category/create
        /v1/global/post/category/delete
        /v1/global/post/category/modify
        /v1/global/post/comment/create
        /v1/global/post/comment/delete
        /v1/global/post/comment/modify
        /v1/global/post/create
        /v1/global/post/delete
        /v1/global/post/modify
        /v1/global/post/reaction/remove
        /v1/global/post/reaction/set
        /v1/global/post/restore
        /v1/global/post/review/approve
        /v1/global/post/review/reject
        /v1/global/post/review/submit
        /v1/global/post/review/withdraw
        /v1/global/post/revision/restore
        /v1/global/post/tag/create
        /v1/global/post/tag/delete
        /v1/group/calendar/create
        /v1/group/calendar/delete
        /v1/group/calendar/event/attendance/mark
        /v1/group/calendar/event/create
        /v1/group/calendar/event/delete
        /v1/group/calendar/event/invite/create
        /v1/group/calendar/event/invite/respond
        /v1/group/calendar/event/modify
        /v1/group/calendar/event/rsvp/set
        /v1/group/calendar/modify
        /v1/group/post/category/create
        /v1/group/post/category/delete
        /v1/group/post/category/modify
        /v1/group/post/comment/create
        /v1/group/post/comment/delete
        /v1/group/post/comment/modify
        /v1/group/post/create
        /v1/group/post/delete
        /v1/group/post/modify
        /v1/group/post/reaction/remove
        /v1/group/post/reaction/set
        /v1/group/post/restore
        /v1/group/post/review/approve
        /v1/group/post/review/reject
        /v1/group/post/review/submit
        /v1/group/post/review/withdraw
        /v1/group/post/revision/restore
        /v1/group/post/tag/create
        /v1/group/post/tag/delete
        /v1/minutes/agenda-item/create
        /v1/minutes/agenda-item/delete
        /v1/minutes/agenda-item/modify
        /v1/minutes/archive
        /v1/minutes/attachment/link
        /v1/minutes/attachment/unlink
        /v1/minutes/create
        /v1/minutes/delete
        /v1/minutes/finalize
        /v1/minutes/import/analyze
        /v1/minutes/import/confirm
        /v1/minutes/modify
        /v1/minutes/participant/add
        /v1/minutes/participant/confirm-from-event
        /v1/minutes/participant/modify
        /v1/minutes/participant/remove
        /v1/minutes/recall
        /v1/minutes/restore
        /v1/minutes/revise
        /v1/minutes/tag/add
        /v1/minutes/tag/remove
        /v1/minutes/trash/restore
        /v1/minutes/unarchive
        /v1/minutes/witness/vote
        /v1/poll/activate
        /v1/poll/close
        /v1/poll/create
        /v1/poll/delete
        /v1/poll/modify
        /v1/poll/option/add
        /v1/poll/option/delete
        /v1/poll/option/modify
        /v1/poll/option/reorder
        /v1/sprint/close
        /v1/sprint/create
        /v1/sprint/delete
        /v1/sprint/modify
        /v1/task/category/create
        /v1/task/category/delete
        /v1/task/category/modify
        /v1/task/comment/create
        /v1/task/comment/delete
        /v1/task/comment/modify
        /v1/task/create
        /v1/task/delete
        /v1/task/modify
    """,
}

# A terv későbbi fázisaiban jönnek (zárolás, munkamenetek).
LATER_PHASES: set[str] = set()
# Csak az audit-admin eszköz vagy a scriptek írják.
WRITTEN_ELSEWHERE = {"AUDIT_ALIAS_LOOKUP"}


def _exempt() -> set[str]:
    return {line.strip() for block in EXEMPT.values() for line in block.splitlines() if line.strip()}


def test_every_modifying_endpoint_is_classified(app):
    paths = {route.path for route in app.routes if isinstance(route, APIRoute)
             and route.methods & {"POST", "PUT", "PATCH", "DELETE"}}
    paths = {path for path in paths if not path.startswith(("/v1/telegram", "/telegram"))}
    unclassified = sorted(paths - set(AUDITED) - _exempt())
    assert unclassified == [], "Nincs besorolva (audit esemény vagy indokolt kivétel kell)"
    assert sorted(set(AUDITED) & _exempt()) == []


def test_every_action_is_written_somewhere():
    source = "".join(path.read_text() for path in APP_DIR.rglob("*.py")
                     if path.name != "actions.py" and "alembic" not in path.parts)
    unused = {action.name for action in AuditAction if f"AuditAction.{action.name}" not in source}
    assert unused - LATER_PHASES - WRITTEN_ELSEWHERE == set()
    assert set(AUDITED.values()) <= {action.name for action in AuditAction}
