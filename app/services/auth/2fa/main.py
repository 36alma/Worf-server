from schemas.IN.user_schema import UserMultiFactorAuthentication
from core import logger,InvalidMultiFactorTypeError
class MultiFactorAuthentication():
    def __init__(self,ip:str,user:UserMultiFactorAuthentication):
        self.ip = ip
        self.user = user
        self.SUPPORTED_TYPES = ["totp","email"]

    def __call__(self):
        pass

    def __multifactortype_is_valid(self):
        if self.user.multi_factor_type in self.SUPPORTED_TYPES:
            logger.debug(True,f"(TOTP_TOKEN:{self.user.multi_factor_token})A megadott multi factor type érvényes. {self.user.multi_factor_type}")
            return True
        else:
            logger.debug(True,f"(TOTP_TOKEN:{self.user.multi_factor_token})A megadott multi factor type nem érvényes. {self.user.multi_factor_type}")
            raise InvalidMultiFactorTypeError(ip=self.ip,message=f"A megadott multi factor type nem érvényes. {self.user.multi_factor_type}")