from schemas.IN import UserMultiFactorAuthentication
from core import logger,InvalidMultiFactorTypeError,InvalidMultiFactorNumberError
from services.auth.MFA import Totp_MFA
class MultiFactorAuthentication():
    def __init__(self,ip:str,user:UserMultiFactorAuthentication):
        self.ip = ip
        self.user = user
        self.SUPPORTED_TYPES = ["totp","email"]

    def __call__(self):
        if self.__multifactortype_is_valid():
            if self.__totp_is_enabled():
                totp = Totp_MFA(ip=self.ip,user=self.user)
                if totp():
                    logger.auth(self.ip,types="MultiFactorAuthentication",e=f"(TOTP_TOKEN:{self.user.multi_factor_token}) Sikeres TOTP ellenőrzés.")
                    return True
                else:
                    raise InvalidMultiFactorNumberError(ip=self.ip,message=f"(TOTP_TOKEN:{self.user.multi_factor_token}) A TOTP kód nem érvényes.")
            else:
                raise InvalidMultiFactorTypeError(ip=self.ip,message=f"(TOTP_TOKEN:{self.user.multi_factor_token}) A TOTP nem engedélyezve.")


    def __multifactortype_is_valid(self):
        if self.user.multi_factor_type in self.SUPPORTED_TYPES:
            logger.debug(True,f"(TOTP_TOKEN:{self.user.multi_factor_token})A megadott multi factor type érvényes. {self.user.multi_factor_type}")
            return True
        else:
            logger.debug(True,f"(TOTP_TOKEN:{self.user.multi_factor_token})A megadott multi factor type nem érvényes. {self.user.multi_factor_type}")
            raise InvalidMultiFactorTypeError(ip=self.ip,message=f"A megadott multi factor type nem érvényes. {self.user.multi_factor_type}")

    def __totp_is_enabled(self):
        if self.user.multi_factor_type == "totp":
            return True
        else:
            raise InvalidMultiFactorTypeError(ip=self.ip,message=f"(TOTP_TOKEN:{self.user.multi_factor_token}) A TOTP nem engedélyezve.")

    def __email_is_enabled(self):
        if self.user.multi_factor_type == "email":
            return True
        else:
            raise InvalidMultiFactorTypeError(ip=self.ip,message=f"(EMAIL_TOKEN:{self.user.email_code}) A email nem engedélyezve.")
