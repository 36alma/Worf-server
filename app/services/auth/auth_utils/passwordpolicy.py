import re


class PasswordPolicy():
    """
    Jelszópolicy ellenőrzése:
    - minimum 8 karakter
    - minimum egy kisbetű
    - minimum egy nagybetű
    - minimum egy szám
    - minimum egy szimbólum
    """
    def __new__(cls, password: str) -> list[str]:  # type: ignore[misc]
        errors: list[str] = []
        if len(password) < 8:
            errors.append("min_length_8")
        if not re.search(r"[a-z]", password):
            errors.append("missing_lower")
        if not re.search(r"[A-Z]", password):
            errors.append("missing_upper")
        if not re.search(r"\d", password):
            errors.append("missing_digit")
        if not re.search(r"[^\w\s]", password):
            errors.append("missing_symbol")
        return errors
