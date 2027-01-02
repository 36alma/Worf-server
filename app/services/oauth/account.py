"""OAuth fiók-oldalak üzleti logikája: regisztráció, elfelejtett jelszó, jelszó-visszaállítás és
email-megerősítés a cookie-mentes OAuth HTML űrlapokhoz.

A natív auth-szolgáltatásokat (services/auth) hívja, de natív kliens-azonosító (client_id/
client_secret, device_type) itt nincs: a bemeneti sémákat `model_construct`-tal építjük, a
validálást (email, név, jelszópolitika) pedig itt ill. a szolgáltatásokban végezzük. A
domain-kivételek HTTPException-ként érkeznek — ezekből `AccountError` lesz magyar, a
felhasználónak megjeleníthető üzenettel (belső részlet nélkül).
"""
from __future__ import annotations

from starlette.exceptions import HTTPException

from core import config, logger
from schemas.IN import User, UserForgetPassword, UserResetPassword, UserVerifyEmail
from services.auth.auth import Auth
from services.auth.auth_utils import PasswordPolicy
from services.security import email_revert
from utils import Emailcheck

# A natív sémák kötelező kliens-mezőinek helyőrzője: a szolgáltatások csak naplózásra használják.
_OAUTH_CLIENT = "oauth-web"
_RESET_TOKEN_LENGTH = 43  # secrets.token_urlsafe(32)
_MAX_VERIFY_TOKEN_LENGTH = 256

_POLICY_MESSAGES = {
    "min_length_8": "legalább 8 karakter",
    "missing_lower": "kisbetű",
    "missing_upper": "nagybetű",
    "missing_digit": "számjegy",
    "missing_symbol": "speciális karakter",
}

# Felhasználói-enumeráció elleni védelem: a sikeres válasz akkor is ugyanez, ha az email
# már regisztrált / nem létezik (a szolgáltatás ilyenkor a tulajdonosnak küld levelet).
REGISTER_DONE = "Ha a regisztráció feldolgozható, emailben értesítünk. Ezután jelentkezz be a fiókoddal."
FORGOT_DONE = ("Ha a megadott email cím regisztrált, küldtünk egy jelszó-visszaállító levelet. "
               "Az új jelszó beállítása után itt jelentkezz be.")
RESET_INVALID = "A jelszó-visszaállító link érvénytelen vagy lejárt. Kérj újat az Elfelejtett jelszó oldalon."
VERIFY_INVALID = "A megerősítő link érvénytelen vagy lejárt. Kérjük, kérj új megerősítő levelet."


class AccountError(Exception):
    """A felhasználónak megjeleníthető hiba (az űrlap újrarajzolásához)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _password_error(password: str, password_rep: str) -> str | None:
    if password != password_rep:
        return "A két jelszó nem egyezik."
    missing = PasswordPolicy(password)
    if not missing:
        return None
    parts = ", ".join(_POLICY_MESSAGES.get(m, m) for m in missing)
    return f"A jelszó nem felel meg a jelszópolitikának (szükséges: {parts})."


def register(ip: str, *, fullname: str, email: str, password: str, password_rep: str,
             accept_terms: bool) -> None:
    """Új fiók létrehozása. Hiba: AccountError; siker után a REGISTER_DONE mutatandó."""
    if config.OPEN_REGISTER is not True:
        raise AccountError("A regisztráció nem engedélyezett.")
    if not accept_terms:
        raise AccountError(
            "A regisztrációhoz el kell fogadnod az ÁSZF-et és az Adatvédelmi tájékoztatót.")
    password_error = _password_error(password, password_rep)
    if password_error:
        raise AccountError(password_error)
    user = User.model_construct(fullname=fullname.strip(), email=email.strip(), password=password,
                                client_id=_OAUTH_CLIENT, client_secret="", device_type=_OAUTH_CLIENT)
    try:
        Auth().create_user(ip=ip, user=user)
    except HTTPException as exc:
        # 400: a szolgáltatás magyar validációs üzenete (név/email); minden más általános.
        if exc.status_code == 400:
            raise AccountError(exc.detail) from None
        raise AccountError("A regisztráció sikertelen. Kérlek, próbáld újra később.") from None


def forgot_password(ip: str, email: str) -> None:
    """Jelszó-visszaállító levél kérése. Formailag hibás email: AccountError; egyébként a
    kimenet mindig azonos (FORGOT_DONE), hogy ne derüljön ki, létezik-e a fiók."""
    email = email.strip()
    if not email or not Emailcheck(email):
        raise AccountError("A megadott email cím nem érvényes.")
    try:
        user = UserForgetPassword.model_construct(email=email, client_id=_OAUTH_CLIENT,
                                                  client_secret="", device_type=_OAUTH_CLIENT)
        Auth().forget_password(ip=ip, user=user)
    except Exception as exc:  # enumeráció-védelem: a hiba sem változtathat a válaszon
        logger.error(ip, {"error_type": type(exc).__name__}, "OAuth elfelejtett jelszó: a kérés feldolgozása sikertelen.")


def check_revert_token(token: str) -> None:
    """Az e-mail-csere visszavonó linkjének érvényessége."""
    try:
        email_revert.check(token)
    except email_revert.RevertError as exc:
        raise AccountError(str(exc)) from None


def revert_email(ip: str, token: str) -> None:
    """Visszaírja a régi címet, majd arra küld jelszó-visszaállító levelet."""
    try:
        old_email = email_revert.revert(ip, token)
    except email_revert.RevertError as exc:
        raise AccountError(str(exc)) from None
    forgot_password(ip, old_email)


def check_reset_token(ip: str, reset_token: str) -> None:
    """A jelszó-visszaállító token érvényessége (felhasználatlan, nem lejárt)."""
    if len(reset_token) != _RESET_TOKEN_LENGTH:
        raise AccountError(RESET_INVALID)
    try:
        valid = Auth().check_reset_token(ip=ip, reset_token=reset_token)
    except HTTPException:
        raise AccountError(RESET_INVALID) from None
    if not valid:
        raise AccountError(RESET_INVALID)


def reset_password(ip: str, *, reset_token: str, newpassword: str, newpassword_rep: str) -> None:
    """Új jelszó beállítása a visszaállító tokennel. Hiba: AccountError."""
    if len(reset_token) != _RESET_TOKEN_LENGTH:
        raise AccountError(RESET_INVALID)
    password_error = _password_error(newpassword, newpassword_rep)
    if password_error:
        raise AccountError(password_error)
    payload = UserResetPassword(reset_token=reset_token, newpassword=newpassword,
                                newpassword_rep=newpassword_rep)
    try:
        result = Auth().reset_password(ip=ip, user=payload, reset_token=reset_token)
    except HTTPException:
        raise AccountError(RESET_INVALID) from None
    if not isinstance(result, dict) or "errors" in result:
        raise AccountError(RESET_INVALID)


def verify_email(ip: str, email_verification_token: str) -> None:
    """Email cím megerősítése a levélben kapott tokennel. Hiba: AccountError."""
    if not email_verification_token or len(email_verification_token) > _MAX_VERIFY_TOKEN_LENGTH:
        raise AccountError(VERIFY_INVALID)
    user = UserVerifyEmail.model_construct(email_verification_token=email_verification_token,
                                           client_id=_OAUTH_CLIENT, client_secret="",
                                           device_type=_OAUTH_CLIENT)
    try:
        result = Auth().verify_email(ip=ip, user=user)
    except HTTPException:
        raise AccountError(VERIFY_INVALID) from None
    if not result:
        raise AccountError(VERIFY_INVALID)
