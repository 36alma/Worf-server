import re

class Emailcheck():
    def __new__(cls, email:str) -> bool:
        if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return True
        else:
            return False
        

