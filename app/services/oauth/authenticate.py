"""OAuth consent-flow felhasználó-hitelesítés — token-kiadás NÉLKÜL.

A cél csak a user_id megállapítása (és a TOTP MFA szükségesség/ellenőrzés) az
authorization code kiadásához. A jelszóellenőrzés timing-safe (dummy hash), hogy ne
szivárogtasson user-létezést (mint a natív login).
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import pyotp

from core import logger, passwordmanger
from db.session import SessionLocal
from models import user_model
from models.user.user_model import Totp_Type
from services.auth.MFA.utils.totp_cover import TOTP_Cover
from utils import emailcheck

# Timing-equalizer: ismeretlen email esetén is végzünk egy hash-verify-t.
_DUMMY_HASH = passwordmanger.Hasher("dummy_timing_equalizer_oauth_x9f2")


@dataclass
class AuthResult:
    user_id: UUID
    mfa_required: bool


def authenticate_credentials(ip: str, email: str, password: str) -> AuthResult | None:
    """Email+jelszó ellenőrzése. Siker: AuthResult; hibás hitelesítő: None."""
    if not email or not emailcheck.Emailcheck(email):
        return None
    with SessionLocal() as Session:
        db_user = Session.query(user_model.User).filter(
            user_model.User.email == email).first()
        hash_to_check = db_user.password if db_user is not None else _DUMMY_HASH
        ok = passwordmanger.Check(db_passsword=hash_to_check, user_password=password)
        if not (ok and db_user is not None and db_user.is_active is True):
            return None
        mfa_required = bool(db_user.is_2fa_enable) and db_user.totp_type == Totp_Type.TOTP
        logger.auth(ip, {"event": "OAuthConsentLogin", "user_id": str(db_user.id)},
                    "OAuth consent hitelesítés sikeres.")
        return AuthResult(user_id=db_user.id, mfa_required=mfa_required)


def verify_totp(ip: str, user_id: UUID, totp_number: str) -> bool:
    """A user TOTP kódjának közvetlen ellenőrzése (TOTP_Cover + pyotp), token nélkül."""
    code = (totp_number or "").strip().replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return False
    with SessionLocal() as Session:
        db_user = Session.query(user_model.User).filter(
            user_model.User.id == user_id).first()
        if db_user is None or not db_user.is_active or not db_user.is_2fa_enable:
            return False
        if db_user.totp_type != Totp_Type.TOTP or db_user.totp_secret is None:
            return False
        secret = TOTP_Cover().decode(db_user.totp_secret)
    valid = pyotp.TOTP(secret).verify(code)
    if valid:
        logger.auth(ip, {"event": "OAuthConsentMFA", "user_id": str(user_id)}, "OAuth TOTP ellenőrzés sikeres.")
    return valid
