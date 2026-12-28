from schemas.IN import UserMultiFactorAuthentication
from core import InvalidTokenError, logger
from services.auth.MFA.utils import email_code
from typing import Literal
from uuid import UUID


class Email_MFA():
    """
    Emailes többfaktoros kód validálását végzi, a kódot kulcsolt hash-ként veti össze az adatbázisban tárolt bejegyzéssel.

    Példa::
        mfa = Email_MFA(ip="127.0.0.1", user=user_payload, user_id="123")
        mfa()  # érvényes kód esetén True-t ad vissza és a kódot felhasználtnak jelöli

    Kivétel lista:
    - InvalidTokenError: ha a kód hibás, lejárt, már felhasznált vagy nem ehhez a felhasználóhoz tartozik.

    Visszatérési érték:
    - True: sikeres validáció esetén.
    - None: ha nem adtak meg email kódot.
    """

    def __init__(self, ip: str, user: UserMultiFactorAuthentication, user_id: UUID):
        self.ip = ip
        self.user = user
        self.user_id = user_id
        logger.debug(True, {"type": "Email_MFA", "event": "Email_MFA"}, "Email_MFA inicializálva.")

    def __call__(self) -> Literal[True] | None:
        if not self.user.email_code:
            return None
        if not email_code.consume(self.user_id, self.user.email_code):
            raise InvalidTokenError(
                ip=self.ip, message="A email kód nem érvényes vagy lejárt.",
                extra={"type": "Email_MFA", "event": "Email_MFA", "user_id": str(self.user_id)})
        logger.auth(
            self.ip, {"type": "Email_MFA", "event": "Email_MFA", "user_id": str(self.user_id)}, "A email kód érvényes.")
        return True
