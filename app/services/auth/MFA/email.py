from schemas.IN import UserMultiFactorAuthentication

class Email_MFA():
    def __init__(self,ip:str,user:UserMultiFactorAuthentication):
        self.ip = ip
        self.user = user

    def __call__(self):
        pass

    