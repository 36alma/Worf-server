"""OAuth consent-flow felhasználó-hitelesítés — token-kiadás NÉLKÜL.

A cél csak a user_id megállapítása (és a TOTP MFA szükségesség/ellenőrzés) az
authorization code kiadásához. A jelszóellenőrzés timing-safe (dummy hash), hogy ne
szivárogtasson user-létezést (mint a natív login).
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction, Reason
from dataclasses import dataclass
from uuid import UUID

import pyotp

from core import logger, passwordmanger
from db.session import SessionLocal
from models import user_model
from models.user.user_model import Totp_Type
from services.auth.MFA import backup_codes
from services.auth.MFA.utils import email_code
from services.auth.MFA.utils.limits import check_mfa_attempt
from services.auth.MFA.utils.totp_cover import TOTP_Cover
from services.auth.owner_confirmation import needs_owner_confirmation, send_owner_confirmation
from services.security import login_guard, protection
from utils import emailcheck

# Timing-equalizer: ismeretlen email esetén is végzünk egy hash-verify-t.
_DUMMY_HASH = passwordmanger.Hasher("dummy_timing_equalizer_oauth_x9f2")


@dataclass
class AuthResult:
    user_id: UUID
    mfa_required: bool
    mfa_type: str = "totp"  # "totp" | "email"
    owner_confirmation_required: bool = False


def authenticate_credentials(ip: str, email: str, password: str) -> AuthResult | None:
    """Email+jelszó ellenőrzése. Siker: AuthResult; hibás hitelesítő: None."""
    if not email or not emailcheck.Emailcheck(email):
        return None
    with SessionLocal() as Session:
        db_user = Session.query(user_model.User).filter(
            user_model.User.email == email).first()
        hash_to_check = db_user.password if db_user is not None else _DUMMY_HASH
        ok = passwordmanger.Check(db_passsword=hash_to_check, user_password=password)
        locked = protection.is_locked(ip, email, db_user.id if db_user is not None else None)
        if not (ok and db_user is not None and db_user.is_active is True):
            if not locked:
                login_guard.failed(ip, email, db_user.id if db_user is not None else None)
            reason = (Reason.UNKNOWN_ACCOUNT if db_user is None
                      else Reason.WRONG_PASSWORD if not ok else Reason.INACTIVE_ACCOUNT)
            audit.record_failure(AuditAction.AUTH_LOGIN, target=db_user and db_user.id, reason=reason,
                                 details={"method": "oauth"})
            return None
        if locked:
            audit.record_failure(AuditAction.AUTH_LOGIN, outcome="denied", target=db_user.id,
                                 reason=Reason.ACCOUNT_LOCKED, details={"method": "oauth"})
            return None
        protection.register_success(ip, email)
        if needs_owner_confirmation(db_user):
            send_owner_confirmation(ip, db_user.email)
            audit.record_failure(AuditAction.AUTH_LOGIN, outcome="denied", target=db_user.id,
                                 reason=Reason.OWNER_CONFIRMATION_REQUIRED, details={"method": "oauth"})
            return AuthResult(user_id=db_user.id, mfa_required=False, owner_confirmation_required=True)
        mfa_required = bool(db_user.is_2fa_enable) and db_user.totp_type in (Totp_Type.TOTP, Totp_Type.EMAIL)
        mfa_type = "email" if db_user.totp_type == Totp_Type.EMAIL else "totp"
        if not mfa_required:
            audit.record_now(AuditAction.AUTH_LOGIN, actor=db_user.id, target=db_user.id,
                             details={"method": "oauth"})
        logger.auth(ip, {"event": "OAuthConsentLogin", "user_id": str(db_user.id)},
                    "OAuth consent hitelesítés sikeres.")
        return AuthResult(user_id=db_user.id, mfa_required=mfa_required, mfa_type=mfa_type)


def send_email_factor(ip: str, user_id: UUID) -> None:
    """Emailes 2FA kód kiküldése a webes flow-ban."""
    email_code.issue_and_send(ip, user_id)


def verify_second_factor(ip: str, user_id: UUID, number: str) -> bool:
    """A fiókon beállított második faktor (TOTP vagy emailes kód) ellenőrzése."""
    code = (number or "").strip().replace(" ", "")
    is_totp_code = len(code) == 6 and code.isdigit()
    if not is_totp_code and backup_codes.normalize(code) is None:
        return False
    check_mfa_attempt(ip, user_id)
    with SessionLocal() as Session:
        db_user = Session.query(user_model.User).filter(
            user_model.User.id == user_id).first()
        if db_user is None or not db_user.is_active or not db_user.is_2fa_enable:
            return False
        method, secret, email = db_user.totp_type, db_user.totp_secret, db_user.email
    if protection.is_locked(ip, email, user_id):
        return False
    if method == Totp_Type.EMAIL:
        valid = email_code.consume(user_id, code)
    elif method == Totp_Type.TOTP and secret is not None:
        valid = (pyotp.TOTP(TOTP_Cover().decode(secret)).verify(code) if is_totp_code
                 else backup_codes.consume(ip, user_id, code))
    else:
        return False
    if not valid:
        login_guard.failed(ip, email, user_id)
        audit.record_failure(AuditAction.AUTH_MFA, target=user_id, reason=Reason.WRONG_CODE,
                             details={"method": "oauth"})
    if valid:
        audit.record_now(AuditAction.AUTH_MFA, actor=user_id, target=user_id, details={"method": "oauth"})
        # 2FA-s fióknál a belépés itt teljes (jelszó után még nem volt az)
        audit.record_now(AuditAction.AUTH_LOGIN, actor=user_id, target=user_id, details={"method": "oauth"})
        logger.auth(ip, {"event": "OAuthConsentMFA", "user_id": str(user_id)}, "OAuth 2FA ellenőrzés sikeres.")
    return valid
