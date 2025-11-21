
import re
from core import AuthenticationError

class Fullnamecheck():
    def __new__(cls,text:str) -> bool:
        if re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",text):
            return True
        elif not re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",text):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az teljes név ellenőrzése során.")