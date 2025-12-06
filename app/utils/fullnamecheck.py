
import re

class Fullnamecheck():
    def __new__(cls,text:str) -> bool:
        if re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",text):
            return True
        else:
            return False