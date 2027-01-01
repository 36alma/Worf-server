from services.audit import writer as audit
from services.audit.actions import AuditAction, Reason
from services.security import login_guard, protection
from core import AuthenticationError, InvalidCredentialsError, PermissionDeniedError, passwordmanger,logger
from schemas.IN import UserLogin
from models import user_model, twofa_tokens_model
from db.session import SessionLocal
from utils import emailcheck
from models.user.user_model import Totp_Type
from services.auth.login.login_handel import LoginHandel
from services.auth.auth_utils import SHACreate
from services.auth.owner_confirmation import (
    OWNER_CONFIRMATION_MESSAGE, needs_owner_confirmation, send_owner_confirmation)
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
DUMMY_HASH = passwordmanger.Hasher("dummy_timing_equalizer_x9f2")  # SECURITY FIX: VULN-013


class Auth_Login():
    """
    Bejelentkezési folyamat kezelése:
    - email érvényesítése és felhasználó lekérdezése
    - jelszó ellenőrzése
    - 2FA/TOTP szükségességének megállapítása
    - tokenek és értesítések létrehozása LoginHandel segítségével
    """

    def __init__(self, ip: str, user: UserLogin) -> None:
        self.ip = ip
        self.user = user

    def __call__(self):
        if self.__email_valid():
            self.__user_valid()
            if self.__password_valid():
                assert self.db_user is not None
                self.__require_owner_confirmation()
                if self.__multimulti_factor_check() and (self.__totp_is_enabled() or self.__email_is_enabled()):
                    raw_token = self.__multifactor_authentication_query_token_generate()
                    params = {'multi_factor_token': raw_token}
                    if self.__email_is_enabled():
                        params['multi_factor_type'] = 'email'
                    return RedirectResponse(
                        url=f"/v1/oauth/multi-factor-authentication?{urlencode(params)}", status_code=303)

                # 2FA not enabled -> proceed with standard login flow.
                login_handel = LoginHandel(
                    ip=self.ip,
                    device_type=self.user.device_type,
                    safe_device=self.user.safe_device,
                    user_id=self.db_user.id,
                    client_id=self.user.client_id,
                    client_secret=self.user.client_secret,
                    device_token=self.user.device_token,
                    device_name=self.user.device_name)
                return login_handel()

    def __email_valid(self):
        """
        Email formátum ellenőrzése; hiba esetén AuthenticationError.
        """
        email_check = emailcheck.Emailcheck(self.user.email)
        if email_check:
            return True
        else:
            raise AuthenticationError(
                ip=self.ip, message="A megadott email cím nem érvényes.", extra={"types": "Auth_Login"})

    def __user_valid(self):
        """
        Felhasználó lekérése email alapján; ismeretlen email esetén `db_user` None marad.
        """
        with SessionLocal() as Session:
            self.db_user = Session.query(user_model.User).filter(
                user_model.User.email == self.user.email).first()

    def __password_valid(self):
        """
        Jelszó ellenőrzése a tárolt hash-sel; hiba, ha nem egyezik.
        """
        hash_to_check = self.db_user.password if self.db_user is not None else DUMMY_HASH
        password = passwordmanger.Check(
            db_passsword=hash_to_check,
            user_password=self.user.password)
        logger.debug(self.ip, {"types": "Auth_Login", "event": "PasswordCheck", "result": bool(password)}, "Jelszó ellenőrzés lefutott.")
        # a zárolás ellenőrzése után is ugyanaz a válasz, mint hibás jelszónál
        user_id = self.db_user.id if self.db_user is not None else None
        locked = protection.is_locked(self.ip, self.user.email, user_id, self.user.device_token)
        if password == True and self.db_user is not None and self.db_user.is_active == True:
            if not locked:
                protection.register_success(self.ip, self.user.email)
                return True
            audit.record_failure(AuditAction.AUTH_LOGIN, outcome="denied", target=self.db_user.id,
                                 reason=Reason.ACCOUNT_LOCKED)
            raise InvalidCredentialsError(
                ip=self.ip, message="Hibás email vagy jelszó.", extra={"types": "Auth_Login"})
        else:
            if not locked:
                login_guard.failed(self.ip, self.user.email, user_id)
            reason = (Reason.UNKNOWN_ACCOUNT if self.db_user is None
                      else Reason.WRONG_PASSWORD if not password else Reason.INACTIVE_ACCOUNT)
            audit.record_failure(AuditAction.AUTH_LOGIN, target=self.db_user and self.db_user.id, reason=reason)
            raise InvalidCredentialsError(
                ip=self.ip, message="Hibás email vagy jelszó.", extra={"types": "Auth_Login"})

    def __require_owner_confirmation(self) -> None:
        """Zárolt fióknál megerősítő levelet küld, és a belépés elutasításra kerül."""
        assert self.db_user is not None
        if needs_owner_confirmation(self.db_user):
            send_owner_confirmation(self.ip, self.db_user.email)
            audit.record_failure(AuditAction.AUTH_LOGIN, outcome="denied", target=self.db_user.id,
                                 reason=Reason.OWNER_CONFIRMATION_REQUIRED)
            raise PermissionDeniedError(
                ip=self.ip, message=OWNER_CONFIRMATION_MESSAGE, client_message=OWNER_CONFIRMATION_MESSAGE,
                extra={"types": "Auth_Login", "user_id": str(self.db_user.id)})

    def __multimulti_factor_check(self):
        if self.db_user.is_2fa_enable:
            return True
        else:
            return False

    def __totp_is_enabled(self):
        if self.db_user.totp_type == Totp_Type.TOTP:
            return True
        else:
            return False

    def __email_is_enabled(self):
        return self.db_user.totp_type == Totp_Type.EMAIL

    def __multifactor_authentication_query_token_generate(self) -> str:
        assert self.db_user is not None
        with SessionLocal() as Session:
            token = SHACreate()
            new_mfa_token = twofa_tokens_model.TwofaTokens(
                user_id=self.db_user.id, token=SHACreate(text=token))
            Session.add(new_mfa_token)
            Session.commit()
            return token
