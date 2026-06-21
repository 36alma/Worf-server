from schemas.IN import UserMultiFactorAuthentication
from core import logger, InvalidTokenError, config, InvalidMultiFactorNumberError, RecordNotFoundError, User2faTypeError, UserNotFoundError, User2faDisable, UserIsInactive
from core.logger import redact
import datetime
from models import user_model, twofa_tokens_model
from db.session import SessionLocal
import pyotp
from services.auth.MFA.utils.totp_cover import TOTP_Cover


class Totp_MFA():
    """
    TOTP alapú kétlépcsős hitelesítést végez a felhasználó megadott kódja alapján.

    Example:
        validator = Totp_MFA(ip="127.0.0.1", user=user_payload)
        is_valid = validator()  # True, ha a TOTP kód érvényes.

    Raises:
        InvalidMultiFactorNumberError: Ha a TOTP kód formátuma érvénytelen vagy nem adható meg.
        InvalidTokenError: Ha a megadott token nem létezik vagy lejárt.
        RecordNotFoundError: Ha a felhasználóhoz nem tartozik TOTP titok.
        User2faTypeError: Ha a felhasználó más 2FA típust használ.
        UserNotFoundError: Ha a felhasználó nem található.
        User2faDisable: Ha a kétlépcsős hitelesítés ki van kapcsolva.
        UserIsInactive: Ha a felhasználó inaktív.

    Returns:
        bool: True értéket ad vissza, ha a TOTP kód sikeresen érvényesítésre kerül.
    """

    def __init__(self, ip: str, user: UserMultiFactorAuthentication):
        self.ip = ip
        self.user = user

    def __call__(self) -> bool | None:
        if self.user.totp_number:
            self.stiped_totp_number = self.__totp_number_strip(self.user.totp_number)
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message=f"(TOTP_NUMBER:{
                    self.user.totp_number}) A TOTP kód nem adható meg.")
        if self.__check_totp_number_length(self.stiped_totp_number):
            if self.__check_token_is_valid():
                self.user_id = self.__get_user_id()
                self.totp_secret = self.__get_totp_secret()
                return self.__check_totp()
            else:
                raise InvalidMultiFactorNumberError(
                    ip=self.ip, message=f"(TOTP_NUMBER:{
                        self.user.totp_number}) A TOTP kód nem érvényes.")
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message=f"(TOTP_NUMBER:{
                    self.user.totp_number}) A TOTP kód nem adható meg.")

    def __check_token_is_valid(self):
        with SessionLocal() as Session:
            db_token = Session.query(twofa_tokens_model.TwofaTokens).filter(
                twofa_tokens_model.TwofaTokens.token == self.stiped_totp_number).first()
            if db_token:
                if self.__check_token_expiry(db_token.expires_at):
                    logger.debug(True, f"(TOKEN:{self.stiped_totp_number}) A token érvényes.")
                    return True
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(TOKEN:{
                            self.stiped_totp_number}) A token lejárt.")
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOKEN:{
                        self.stiped_totp_number}) A megadott token nem érvényes.")

    def __check_token_expiry(self, token_expires_at: datetime.datetime):
        if datetime.datetime.now(config.Timezone_OBJ) < token_expires_at:
            return True
        else:
            raise InvalidTokenError(
                ip=self.ip, message=f"(TOKEN:{
                    self.user.multi_factor_token}) A token lejárt.")

    def __check_totp_number_length(self, totp_number: str):
        if len(totp_number) == 6:
            try:
                int(totp_number)
                logger.debug(True, f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvényes.")
                return True
            except ValueError:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvénytelen, nem szám.")
        else:
            raise InvalidTokenError(
                ip=self.ip, message=f"(TOTP_NUMBER:{totp_number}) A TOTP kód formátuma érvénytelen.")

    def __totp_number_strip(self, totp_number: str):
        return totp_number.lower().strip().replace(" ", "")

    def __get_user_id(self):
        with SessionLocal() as Session:
            db_user = Session.query(twofa_tokens_model.TwofaTokens).filter(
                twofa_tokens_model.TwofaTokens.token == self.user.multi_factor_token).first()
            if db_user:
                if db_user.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                    return db_user.user_id
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(TOKEN:{
                            self.user.multi_factor_token}) A token lejárt.")
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(TOKEN:{
                        self.user.multi_factor_token}) A megadott token nem érvényes.")

    def __get_totp_secret(self):
        with SessionLocal() as Session:
            db_user = Session.query(
                user_model.User).filter(
                user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active == True:
                    if db_user.is_2fa_enable == True:
                        if db_user.totp_type == user_model.Totp_Type.TOTP:
                            if db_user.totp_secret is not None:
                                logger.debug(
                                    True, f"(USER_ID:{
                                        self.user_id}) A felhasználóhoz tartozik TOTP titok.")
                                return TOTP_Cover().decode(db_user.totp_secret)
                            else:
                                raise RecordNotFoundError(
                                    ip=self.ip, message=f"(USER_ID:{
                                        self.user_id}) A felhasználóhoz nem tartozik TOTP titok.")
                        else:
                            raise User2faTypeError(
                                ip=self.ip, message=f"(USER_ID:{
                                    self.user_id}) A felhasználó nem TOTP alapú 2FA-t használ.")
                    else:
                        raise User2faDisable(
                            ip=self.ip, message=f"(USER_ID:{
                                self.user_id}) A kétlépcsős hitelesítés ki van kapcsolva.")
                else:
                    raise UserIsInactive(
                        ip=self.ip, message=f"(USER_ID:{
                            self.user_id}) A felhasználó inaktív.")
            else:
                raise UserNotFoundError(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) A felhasználó nem található.")

    def __check_totp(self):
        if self.totp_secret:
            totp = pyotp.TOTP(self.totp_secret)
            if totp.verify(self.stiped_totp_number):
                # SECURITY FIX: VULN-005
                logger.debug(
                    True, f"(USER_MFA_TOKEN:{
                        redact(
                            self.user.multi_factor_token)}) A TOTP kód érvényes.")
                return True
            else:
                raise InvalidMultiFactorNumberError(
                    ip=self.ip, message=f"(USER_MFA_TOKEN:{
                        redact(
                            self.user.multi_factor_token)}) A TOTP kód nem érvényes.")  # SECURITY FIX: VULN-005
        else:
            raise RecordNotFoundError(
                ip=self.ip, message=f"(USER_ID:{
                    self.user_id}) A felhasználóhoz nem tartozik TOTP titok.")
