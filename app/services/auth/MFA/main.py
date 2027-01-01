from services.audit import writer as audit
from services.audit.actions import AuditAction, Reason
import datetime
from uuid import UUID
from fastapi import HTTPException
from services.auth.auth_utils import SHACreate
from services.auth.MFA.totp import Totp_MFA
from services.auth.MFA import backup_codes
from services.auth.MFA.utils import email_code
from services.auth.MFA.utils.limits import check_mfa_attempt
from services.auth.MFA.email import Email_MFA
from services.auth.login.login_handel import LoginHandel
from services.security import login_guard, protection
from schemas.IN import UserMultiFactorAuthentication
from core import logger, InvalidMultiFactorTypeError, InvalidMultiFactorNumberError, InvalidTokenError, config
from models import twofa_tokens_model
from db.session import SessionLocal
from models import user_model


class MultiFactorAuthentication_Class():
    """
    Többfaktoros hitelesítést vezérlő osztály:
    - Multi factor token érvényesítése
    - TOTP vagy email alapú 2FA ellenőrzése
    - Siker esetén bejelentkezés lebonyolítása (LoginHandel)
    """

    def __init__(self, ip: str, user: UserMultiFactorAuthentication):
        """
        ip: kliens IP címe.
        user: a 2FA-hoz szükséges adatok (token, típus, email kód stb.).
        """
        self.ip = ip
        self.user = user
        self.client_id = self.user.client_id
        self.SUPPORTED_TYPES = ["totp", "email"]

    def __call__(self):
        """
        Fő futtatás: token ellenőrzés, 2FA típus validálás, majd TOTP/email folyamat.
        """
        if self.__multifactor_token_is_valid():
            if self.__multifactortype_is_valid():
                self.user_id = self.__get_user_id()
                self.__check_method_matches_account()
                email = self.__get_email()
                self.__check_not_locked(email)
                try:
                    return self.__verify_factor()
                except HTTPException as exc:
                    if exc.status_code != 429:
                        login_guard.failed(self.ip, email, self.user_id)
                    reason = Reason.RATE_LIMIT if exc.status_code == 429 else Reason.WRONG_CODE
                    audit.record_failure(AuditAction.AUTH_MFA, target=self.user_id, reason=reason)
                    raise

    def __get_email(self) -> str:
        with SessionLocal() as Session:
            row = Session.query(user_model.User.email).filter(user_model.User.id == self.user_id).first()
        return str(row[0]) if row else ""

    def __check_not_locked(self, email: str) -> None:
        """Zárolt fióknál ugyanaz a válasz, mint hibás kódnál."""
        if not protection.is_locked(self.ip, email, self.user_id, self.user.device_token):
            return
        audit.record_failure(AuditAction.AUTH_MFA, outcome="denied", target=self.user_id,
                             reason=Reason.ACCOUNT_LOCKED)
        raise InvalidMultiFactorNumberError(ip=self.ip, message="A TOTP kód nem érvényes.", extra={})

    def __verify_factor(self) -> dict[str, str]:
        if self.user.multi_factor_type == "totp":
            check_mfa_attempt(self.ip, self.user_id)
            if self.user.backup_code:
                if backup_codes.consume(self.ip, self.user_id, self.user.backup_code):
                    return self.__complete_login()
                raise InvalidMultiFactorNumberError(ip=self.ip, message="A TOTP kód nem érvényes.", extra={})
            if self.__totp_check():
                return self.__complete_login()
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message="A TOTP kód nem érvényes.", extra={})
        if self.user.email_code is None:
            email_code.issue_and_send(self.ip, self.user_id)
            return {"message": "Email kód küldve."}
        check_mfa_attempt(self.ip, self.user_id)
        if self.__email_check_code() and Email_MFA(ip=self.ip, user=self.user, user_id=self.user_id)():
            return self.__complete_login()
        raise InvalidMultiFactorNumberError(
            ip=self.ip, message="A email kód nem érvényes.", extra={})

    def __check_method_matches_account(self) -> None:
        """A kért 2FA módnak a fiókon beállítottnak kell lennie (nincs TOTP -> email visszaléptetés)."""
        expected = user_model.Totp_Type.TOTP if self.user.multi_factor_type == "totp" else user_model.Totp_Type.EMAIL
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if db_user is None or not db_user.is_active or not db_user.is_2fa_enable or db_user.totp_type != expected:
                raise InvalidMultiFactorTypeError(
                    ip=self.ip, message="A kért 2FA mód ennél a fióknál nem használható.",
                    extra={"multi_factor_type": str(self.user.multi_factor_type)})

    def __complete_login(self):
        self.__consume_token()
        return LoginHandel(
            ip=self.ip,
            device_type=self.user.device_type,
            safe_device=self.user.safe_device,
            user_id=self.user_id,
            client_id=self.client_id,
            client_secret=self.user.client_secret,
            device_token=self.user.device_token,
            device_name=self.user.device_name)()

    def __consume_token(self) -> None:
        """A 2FA token egyszer használható: atomikusan felhasználtra állítjuk."""
        model = twofa_tokens_model.TwofaTokens
        with SessionLocal() as Session:
            updated = Session.query(model).filter(model.token == self.token, model.used.is_(False)).update(
                {model.used: True, model.used_at: datetime.datetime.now(config.Timezone_OBJ)},
                synchronize_session=False)
            if updated == 1:
                audit.record(Session, AuditAction.AUTH_MFA, actor=self.user_id, target=self.user_id)
            Session.commit()
        if updated != 1:
            raise InvalidTokenError(
                ip=self.ip, message="A multi factor token már fel lett használva.", extra={})

    def __multifactortype_is_valid(self):
        """
        Ellenőrzi, hogy a kért 2FA típus támogatott-e (totp vagy email).
        """
        if self.user.multi_factor_type in self.SUPPORTED_TYPES:
            logger.debug(True, {"event": "MFADebug", "multi_factor_type": str(self.user.multi_factor_type)}, "A megadott multi factor type érvényes.")
            return True
        else:
            logger.debug(True, {"event": "MFADebug", "multi_factor_type": str(self.user.multi_factor_type)}, "A megadott multi factor type nem érvényes.")
            raise InvalidMultiFactorTypeError(
                ip=self.ip, message="A megadott multi factor type nem érvényes.",
                extra={"multi_factor_type": str(self.user.multi_factor_type)})

    def __multifactor_token_is_valid(self):
        """
        2FA token meglétét és lejárati idejét ellenőrzi a TwoFA táblában.
        """
        if self.user.multi_factor_token:
            self.token = SHACreate(self.user.multi_factor_token)
            with SessionLocal() as Session:
                db_token = Session.query(twofa_tokens_model.TwofaTokens).filter(
                    twofa_tokens_model.TwofaTokens.token == self.token,
                    twofa_tokens_model.TwofaTokens.used.is_(False)).first()
                if db_token:
                    if db_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                        # SECURITY FIX: VULN-005
                        logger.debug(True, {"event": "MFADebug"}, "A multi factor token érvényes.")
                        return True
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message="A multi factor token lejárt.", extra={})
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message="A multi factor token nem érvényes.", extra={})
        else:
            raise InvalidTokenError(
                ip=self.ip, message="A multi factor token nem érvényes.", extra={})

    def __get_user_id(self) -> UUID:
        """
        User ID kinyerése a megadott 2FA token alapján.
        """
        with SessionLocal() as Session:
            db_user = Session.query(twofa_tokens_model.TwofaTokens).filter(
                twofa_tokens_model.TwofaTokens.token == self.token).first()
            if db_user:
                return db_user.user_id
            else:
                raise InvalidTokenError(
                    ip=self.ip, message="A megadott token nem érvényes.", extra={})

    def __email_check_code(self):
        """
        Ellenőrzi a beküldött email kód formátumát (6 számjegy).
        """
        if self.user.email_code and len(self.user.email_code) == 6:
            return True
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message="A email kód nem érvényes.", extra={})

    def __totp_check(self):
        """
        TOTP kód validálása; siker esetén naplóz.
        """
        totp = Totp_MFA(ip=self.ip, user=self.user)
        if totp():
            logger.auth(
                self.ip, {"event": "MultiFactorAuthentication"}, "Sikeres TOTP ellenőrzés.")
            return True
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message="A TOTP kód nem érvényes.", extra={})
