import re

class Emailcheck():
    """Egyszerű e-mail formátumellenőrző.

    Használat:
        >>> Emailcheck("user@example.com")
        True

    Visszatérés:
        bool - True, ha az e-mail cím illeszkedik az alap reguláris kifejezésre, különben False.
    """

    def __new__(cls, email:str) -> bool:  # type: ignore[misc]
        if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return True
        else:
            return False
        

