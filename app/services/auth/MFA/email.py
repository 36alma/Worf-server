from schemas.IN import UserMultiFactorAuthentication
from core import InvalidMultiFactorNumberError, InvalidTokenError, DataEncryption, config, logger
from core.logger import redact
from db.session import SessionLocal
from models import multifactorauthentication_email_code_model
import datetime
from typing import Literal
from uuid import UUID


class Email_MFA():
    """
    Emailes többfaktoros kód validálását végzi, a kódot hash-é alakítja és összeveti az adatbázisban tárolt bejegyzéssel.

    Példa::
        mfa = Email_MFA(ip="127.0.0.1", user=user_payload, user_id="123")
        mfa()  # érvényes kód esetén True-t ad vissza és a kódot felhasználtnak jelöli

    Kivétel lista:
    - InvalidMultiFactorNumberError: ha a megadott kód típusa hibás.
    - InvalidTokenError: ha a kód lejárt, nem létezik vagy nem ehhez a felhasználóhoz tartozik.

    Visszatérési érték:
    - True: sikeres validáció esetén.
    - None: ha nem adtak meg email kódot.
    """

    def __init__(self, ip: str, user: UserMultiFactorAuthentication, user_id: UUID):
        self.ip = ip
        self.user = user
        self.user_id = user_id
        logger.debug(True, "Email_MFA inicializálva.")

    def __call__(self) -> Literal[True] | None:
        if self.user.email_code:
            hash_code = self._email_code_convert_to_hash()
            with SessionLocal() as Session:
                db_code = Session.query(multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode).filter(
                    multifactorauthentication_email_code_model.MultifactorAuthenticationEmailCode.code == hash_code).first()
                if db_code:
                    if db_code.user_id == self.user_id:
                        if db_code.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                            db_code.used = True
                            db_code.used_at = datetime.datetime.now(config.Timezone_OBJ)
                            Session.commit()
                            logger.auth(
                                self.ip, types="Email_MFA", e=f"(MULTI_FACTOR_TOKEN:{
                                    redact(
                                        self.user.multi_factor_token)}) A email kód érvényes.")  # SECURITY FIX: VULN-005
                            return True
                        else:
                            raise InvalidTokenError(
                                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                                    redact(
                                        self.user.multi_factor_token)}) A email kód lejárt.")  # SECURITY FIX: VULN-005
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                                redact(
                                    self.user.multi_factor_token)}) A email kód nem a megadott felhasználóhoz tartozik.")  # SECURITY FIX: VULN-005
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                            redact(
                                self.user.multi_factor_token)}) A email kód nem érvényes.")  # SECURITY FIX: VULN-005
        return None

    def _email_code_convert_to_hash(self):
        if isinstance(self.user.email_code, str):
            return DataEncryption().encrypt(bytes(self.user.email_code, "utf-8"))
        else:
            raise InvalidMultiFactorNumberError(
                ip=self.ip, message=f"(MULTI_FACTOR_TOKEN:{
                    redact(
                        self.user.multi_factor_token)}) A email kód nem érvényes.")  # SECURITY FIX: VULN-005
