import re
from uuid import UUID

from core import InvalidTokenError

_EXPO_TOKEN = re.compile(r"Expo(nent)?PushToken\[[^\]]+\]")


def EnsureExpoToken(ip: str, user_id: UUID, push_token: str) -> None:
    """Csak Expo push token fogadható el; hibás formátumnál `InvalidTokenError`."""
    if not _EXPO_TOKEN.fullmatch(push_token):
        raise InvalidTokenError(message="Érvénytelen push token formátum.", extra={"user_id": str(user_id)}, ip=ip)
