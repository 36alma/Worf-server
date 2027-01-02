from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from schemas.IN.security import (
    AdminRevokeSessions, AdminSessions, BackupCodeStatus, BanIP, BanList, GdprExportRequest, GenerateBackupCodes,
    LockAccount, LockList, MfaConfirm, MfaEmailCode, MySessions, RevokeAllSessions, RevokeSession, UnbanIP, UnlockAccount)
from services.auth.MFA import backup_codes, self_service
from services.auth.token.access import AccessTokenUserID
from services.permissions import RequiredPermissions
from services.security import admin, gdpr, sessions
from services.user.utils.get.user_id_corver import UserID
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/security", tags=["Security"], dependencies=[Depends(rate_limit(30, 5))])


def _actor(ip: str, bearer: str) -> UUID:
    return AccessTokenUserID(ip=ip, access_token=bearer)  # type: ignore[return-value]


class Security_API:
    def __init__(self) -> None:
        self._register_account_routes()
        self._register_ip_routes()
        self._register_own_routes()
        self._register_own_mfa_routes()
        self._register_admin_session_routes()

    def _register_account_routes(self) -> None:
        @app.post("/account/lock")
        @RequiredPermissions("security.account.manage")
        def lock_account(user: LockAccount, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            admin.lock_account(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id), user.reason,
                               user.hours, user.totp)
            return {"message": "A fiók zárolva."}

        @app.post("/account/unlock")
        @RequiredPermissions("security.account.manage")
        def unlock_account(user: UnlockAccount, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            admin.unlock_account(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id), user.totp)
            return {"message": "A zárolás feloldva."}

        @app.post("/account/locks")
        @RequiredPermissions("security.account.manage")
        def list_locks(user: LockList, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            return {"locks": admin.list_locks(user.limit, user.offset)}

    def _register_ip_routes(self) -> None:
        @app.post("/ip/ban")
        @RequiredPermissions("security.ip.manage")
        def ban_ip(user: BanIP, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            ban_id = admin.ban_ip(ip, _actor(ip, user.Bearer), user.ip, user.reason, user.days, user.totp)
            return {"message": "Az IP-cím tiltva.", "ban_id": ban_id}

        @app.post("/ip/unban")
        @RequiredPermissions("security.ip.manage")
        def unban_ip(user: UnbanIP, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            count = admin.unban_ip(ip, _actor(ip, user.Bearer), user.ban_id, user.ip, user.totp)
            return {"message": "A tiltás feloldva.", "count": count}

        @app.post("/ip/bans")
        @RequiredPermissions("security.ip.manage")
        def list_bans(user: BanList, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            return {"bans": admin.list_bans(user.limit, user.offset)}

    def _register_own_routes(self) -> None:
        """A saját fiók műveletei; a felhasználót a Bearer azonosítja, külön jogosultság nem kell."""
        @app.post("/sessions")
        def my_sessions(user: MySessions, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return sessions.list_own(ip, user.Bearer)

        @app.post("/sessions/revoke")
        def revoke_my_session(user: RevokeSession, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            sessions.revoke_own(ip, user.Bearer, user.password, user.session_id)
            return {"message": "Az eszköz kiléptetve."}

        @app.post("/sessions/revoke-all")
        def revoke_my_sessions(user: RevokeAllSessions, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            count = sessions.revoke_all_own(ip, user.Bearer, user.password, user.keep_current)
            return {"message": "Kiléptetve.", "count": count}

        @app.post("/backup-codes/generate")
        def generate_backup_codes(user: GenerateBackupCodes, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"codes": sessions.generate_backup_codes(ip, user.Bearer, user.password, user.totp)}

        @app.post("/gdpr/export-request")
        def request_data_export(user: GdprExportRequest, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            gdpr.request_export(GetIP(request), user.Bearer)
            return {"message": "A kérést rögzítettük. Az adataidat egy hónapon belül megkapod."}

        @app.post("/backup-codes/status")
        def backup_code_status(user: BackupCodeStatus, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"remaining": backup_codes.remaining(sessions.current_session(ip, user.Bearer).user_id)}

    def _register_own_mfa_routes(self) -> None:
        """A 2FA-módosítás kiegészítő lépései (a módosítás maga: POST /v1/user/editprofile)."""
        @app.post("/mfa/confirm")
        def confirm_mfa(user: MfaConfirm, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            self_service.confirm(ip, _actor(ip, user.Bearer), user.code)
            return {"message": "A kétlépcsős azonosítás bekapcsolva."}

        @app.post("/mfa/email-code")
        def send_mfa_email_code(user: MfaEmailCode, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            self_service.send_current_code(ip, _actor(ip, user.Bearer), user.password)
            return {"message": "Email kód küldve."}

    def _register_admin_session_routes(self) -> None:
        @app.post("/admin/sessions")
        @RequiredPermissions("security.session.view")
        def user_sessions(user: AdminSessions, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return sessions.list_for_admin(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id),
                                           user.reason, user.totp)

        @app.post("/admin/sessions/revoke")
        @RequiredPermissions("security.session.revoke")
        def revoke_user_session(user: AdminRevokeSessions, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            count = sessions.revoke_for_admin(ip, _actor(ip, user.Bearer), UserID().decode(user.user_id),
                                              user.session_id, user.totp)
            return {"message": "Kiléptetve.", "count": count}


Security_API()
