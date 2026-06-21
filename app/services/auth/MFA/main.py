import secrets
import datetime
import asyncio
from uuid import UUID
from services.auth.auth_utils import SHACreate
from services.auth.MFA.totp import Totp_MFA
from services.notifiers import Notifiers
from services.auth.MFA.email import Email_MFA
from services.auth.login.login_handel import LoginHandel
from schemas.IN import UserMultiFactorAuthentication
from core import logger, InvalidMultiFactorTypeError, InvalidMultiFactorNumberError, InvalidTokenError, config, DataEncryption
from core.logger import redact
from models import twofa_tokens_model
from db.session import SessionLocal
from models import multifactorauthentication_email_code_model
from conf.notifiers.structures.auth.email_mfa import EmailMFA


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
                if self.__totp_is_enabled():
                    totp_result = self.__totp_check()
                    if totp_result == True:
                        login_handel = LoginHandel(
                            ip=self.ip,
                            device_type=self.user.device_type,
                            safe_device=self.user.safe_device,
                            user_id=self.user_id,
                            client_id=self.client_id,
                            client_secret=self.user.client_secret,
                            device_token=self.user.device_token)()
                        return login_handel
                    else:
                        raise InvalidMultiFactorNumberError(
                            ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                                redact(
                                    self.token)}) A TOTP kód nem érvényes.")  # SECURITY FIX: VULN-005
                elif self.__email_is_enabled():
                    if self.user.email_code is not None:
                        if self.__email_check_code():
                            email_result = Email_MFA(
                                ip=self.ip, user=self.user, user_id=self.user_id)()
                            if email_result == True:
                                login_handel = LoginHandel(
                                    ip=self.ip,
                                    device_type=self.user.device_type,
                                    safe_device=self.user.safe_device,
                                    user_id=self.user_id,
                                    client_id=self.client_id,
                                    client_secret=self.user.client_secret,
                                    device_token=self.user.device_token)()
                                return login_handel
                            else:
                                raise InvalidMultiFactorNumberError(
                                    ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                                        redact(
                                            self.token)}) A email kód nem érvényes.")  # SECURITY FIX: VULN-005
                    else:
                        code = self.__get_email_code()
                        self.__send_email_code(code)
                        return {"message": "Email kód küldve."}

    def __multifactortype_is_valid(self):
        """
        Ellenőrzi, hogy a kért 2FA típus támogatott-e (totp vagy email).
        """
        if self.user.multi_factor_type in self.SUPPORTED_TYPES:
            logger.debug(
                True, f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)})A megadott multi factor type érvényes. {
                    self.user.multi_factor_type}")  # SECURITY FIX: VULN-005
            return True
        else:
            logger.debug(
                True, f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)})A megadott multi factor type nem érvényes. {
                    self.user.multi_factor_type}")  # SECURITY FIX: VULN-005
            raise InvalidMultiFactorTypeError(
                ip=self.ip, message=f"A megadott multi factor type nem érvényes. {
                    self.user.multi_factor_type}")

    def __totp_is_enabled(self):
        """
        Megerősíti, hogy a TOTP csatorna a kért mód.
        """
        if self.user.multi_factor_type == "totp":
            return True
        else:
            raise InvalidMultiFactorTypeError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) A TOTP nem engedélyezve.")  # SECURITY FIX: VULN-005

    def __email_is_enabled(self):
        """
        Megerősíti, hogy az email csatorna a kért mód.
        """
        if self.user.multi_factor_type == "email":
            return True
        else:
            raise InvalidMultiFactorTypeError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) A email nem engedélyezve.")  # SECURITY FIX: VULN-005

    def __multifactor_token_is_valid(self):
        """
        2FA token meglétét és lejárati idejét ellenőrzi a TwoFA táblában.
        """
        if self.user.multi_factor_token:
            self.token = SHACreate(self.user.multi_factor_token)
            with SessionLocal() as Session:
                db_token = Session.query(twofa_tokens_model.TwofaTokens).filter(
                    twofa_tokens_model.TwofaTokens.token == self.token).first()
                if db_token:
                    if db_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                        # SECURITY FIX: VULN-005
                        logger.debug(
                            True, f"(MULTI_FACTOR_TOKEN:{
                                redact(
                                    self.token)}) A multi factor token érvényes.")
                        return True
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                                redact(
                                    self.token)}) A multi factor token lejárt.")  # SECURITY FIX: VULN-005
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                            redact(
                                self.token)}) A multi factor token nem érvényes.")  # SECURITY FIX: VULN-005
        else:
            raise InvalidTokenError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.user.multi_factor_token)}) A multi factor token nem érvényes.")  # SECURITY FIX: VULN-005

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
                    ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                        redact(
                            self.token)}) A megadott token nem érvényes.")  # SECURITY FIX: VULN-005

    def __email_generate_code(self):
        """
        Új 6 jegyű email kód generálása és titkosított tárolása.
        """
        with SessionLocal() as Session:
            code = f"{secrets.randbelow(1000000):06d}"
            hash_code = DataEncryption().encrypt(code)
            with SessionLocal() as Session:
                new_code = multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode(
                    user_id=self.user_id,
                    code=hash_code
                )
                Session.add(new_code)
                Session.commit()
                return code

    def __email_check_code_already_created(self) -> str | bool:
        """
        Meglévő, nem lejárt email kód lekérdezése; False ha nincs vagy lejárt.
        """
        with SessionLocal() as Session:
            db_code = Session.query(multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode).filter(
                multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode.user_id == self.user_id).first()
            if db_code:
                if db_code.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                    # SECURITY FIX: VULN-005
                    logger.debug(
                        self.ip, f"(MULTI_FACTOR_TOKEN:{
                            redact(
                                self.token)}) A email kód érvényes.")
                    return db_code.code
                else:
                    # SECURITY FIX: VULN-005
                    logger.debug(
                        self.ip, f"(MULTI_FACTOR_TOKEN:{
                            redact(
                                self.token)}) A email kód lejárt.")
                    return False
            else:
                # SECURITY FIX: VULN-005
                logger.debug(
                    self.ip, f"(MULTI_FACTOR_TOKEN:{
                        redact(
                            self.token)}) A email kód nem található.")
                return False

    def __email_check_code(self):
        """
        Ellenőrzi a beküldött email kód formátumát (6 számjegy).
        """
        if self.user.email_code and len(self.user.email_code) == 6:
            return True
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) A email kód nem érvényes.")  # SECURITY FIX: VULN-005

    def __totp_check(self):
        """
        TOTP kód validálása; siker esetén naplóz.
        """
        totp = Totp_MFA(ip=self.ip, user=self.user)
        if totp():
            logger.auth(
                self.ip,
                types="MultiFactorAuthentication",
                e=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) Sikeres TOTP ellenőrzés.")  # SECURITY FIX: VULN-005
            return True
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) A TOTP kód nem érvényes.")  # SECURITY FIX: VULN-005

    def __get_email_code(self):
        """
        Visszaad egy érvényes email kódot (új generálás vagy meglévő felhasználása).
        """
        code_result = self.__email_check_code_already_created()
        if code_result == False:
            code = self.__email_generate_code()
        elif isinstance(code_result, str):
            code = code_result
        else:
            raise InvalidMultiFactorTypeError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.token)}) A email kód nem érvényes.")  # SECURITY FIX: VULN-005
        return code

    def __send_email_code(self, code: str):
        """
        Emailes 2FA kód kiküldése értesítőn keresztül (10 perc érvényességgel).
        """
        expires_at = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)
        email = EmailMFA(receiver_user_id=self.user_id, email_code=code, expires_at=expires_at)
        notifiers = Notifiers(ip=self.ip, types=["mail"], message_obj=email)
        asyncio.run(notifiers())
