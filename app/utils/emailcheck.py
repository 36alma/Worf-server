import re
from core.errorhandel import AuthenticationError

class Emailcheck:
    def __new__(cls, email:str) -> bool:
        if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return True
        elif not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az email ellenőrzése során.")
        

