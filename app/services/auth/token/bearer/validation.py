from core import AuthenticationError
from core.logger import redact
from schemas.IN import Bearer
from services.auth.token.access import AccessTokenCheck


class BearerValidation_Class():
    """
    Bearer(JWT) validation
    Paraméterek:
        bearer: Bearer schema object
        ip: IP cím
    Visszatérési érték:
        bool: True ha a bearer(JWT) érvényes
    Kivételek:
        AuthenticationError: Ha a bearer(JWT) hiányzik

    Példa:
        bearer_validation = BearerValidation_Class(bearer=Bearer(Bearer="1234567890"),ip="127.0.0.1")()
        if bearer_validation == True:
            print("A bearer(JWT) érvényes.")
    """

    def __init__(self, bearer: Bearer, ip: str):
        self.bearer = bearer
        self.ip = ip

    def __call__(self):
        if self.bearer.Bearer:
            access_token_check = AccessTokenCheck(ip=self.ip, access_token=self.bearer.Bearer)()
            if access_token_check == True:  # pyright: ignore[reportUnnecessaryComparison]
                return True
        else:
            raise AuthenticationError(
                ip=self.ip, message=f"(ACCESS_TOKEN:{
                    redact(
                        self.bearer.Bearer)}) A hozzáférési token hiányzik.")  # SECURITY FIX: VULN-005
