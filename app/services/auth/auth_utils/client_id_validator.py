import re


class isValidUUIDv7():
    """
    Validates whether a string is a UUIDv7.

    Usage:
        is_valid = isValidUUIDv7("01890eab-52fd-7f86-8c07-dca6368fd3aa")

    Returns:
        bool: True when the string matches UUID structure, version 7, and a valid variant; False otherwise.
    """
    def __new__(cls, uuid: str) -> bool:  # type: ignore[misc]
        uuid_regex = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        if not re.match(uuid_regex, uuid.lower()):
            return False
        if uuid[14] != '7':
            return False

        if uuid[19].lower() not in ['8', '9', 'a', 'b']:
            return False

        return True
