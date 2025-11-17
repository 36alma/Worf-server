import os, base64
from argon2 import PasswordHasher
import re
from argon2.exceptions import VerifyMismatchError
class Token():
    def __init__(self) -> None:
        self.ph = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            salt_len=16,
            hash_len=32
        )
        self.ARGON2ID_PATTERN = re.compile(r'^\$argon2id\$v=19\$m=\d+,t=\d+,p=\d+\$[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+$')
    
    def hash_check(self,hash:str)-> bool:
        return bool(self.ARGON2ID_PATTERN.fullmatch(hash))
    
    def create_token(self) -> str:
        return self.ph.hash(base64.urlsafe_b64encode(s=os.urandom(64)).decode())
    
    def hasher(self,hash:str) -> str:
        return self.ph.hash(hash)
    
    def token_check(self,UserTokenHash:str,DBTokenHash:str) -> bool:
        if self.hash_check(UserTokenHash) == True and self.hash_check(DBTokenHash) == True:
            try:
                self.ph.verify(DBTokenHash,UserTokenHash)
                return True
            except VerifyMismatchError:
                return False
        else:
            return False
        
token = Token()
print(token.create_token())