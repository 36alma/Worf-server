from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from ..errorhandel import AuthenticationError


class PasswordManger():
    def __init__(self) -> None:
        self.ph = PasswordHasher()
    def Check(self,db_passsword:str,user_password:str) -> bool:
        try:
            self.ph.verify(hash=db_passsword,password=user_password)
            return True
        except VerifyMismatchError:
            return False
        except Exception:
            raise AuthenticationError("Ismeretlen hiba történt a jelszó ellenőrzése során.")
        
    def Hasher(self,password:str):
        return self.ph.hash(password=password)
    
    def GenerateToken(self) -> str:
        import secrets
        return secrets.token_urlsafe(32)
    def TokenExpireTime(self,minutes:int):
        from datetime import datetime, timedelta
        return datetime.now() + timedelta(minutes=minutes)
        
passwordmanger = PasswordManger()
