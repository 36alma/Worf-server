import jwt
import datetime
from core import config
from uuid import UUID


class JwtTokenEncoded():
    """JWT access token generálására szolgáló helper objektum.

    Használat:
        token = JwtTokenEncoded(user_id="011b4b4d-98f5-4fec-8af7-bb57cfae2736",
        jti="21e9e8eca2da52c82804a42261e18fecd679122a154e84e926801866fce07e50",
        days=1)

    Paraméterek:
        user_id: A felhasználó azonosítója, amely a tokenben szerepel.
        days, seconds, microseconds, milliseconds, minutes, hours, weeks:
            A lejárati időt meghatározó timedelta komponensek.

    A generált payload dict felépítése:
        {
            "user_id": str,            # felhasználó azonosítója
            "jti": str,                # egyedi token azonosító (JTI)
            "ita": datetime.datetime,  # kiállítás ideje
            "exp": datetime.datetime   # lejárat ideje
        }
    """
    def __new__(cls, user_id: UUID, jti: str, days: int = 0, seconds: int = 0, microseconds: int = 0, milliseconds: int = 0, minutes: int = 0, hours: int = 0, weeks: int = 0):  # type: ignore[misc]
        exp = datetime.datetime.now() + datetime.timedelta(days=days, seconds=seconds, microseconds=microseconds,
                                                           milliseconds=milliseconds, minutes=minutes, hours=hours, weeks=weeks)
        payload = {
            "user_id": str(user_id),
            "jti": jti,
            "ita": int(datetime.datetime.now(config.Timezone_OBJ).timestamp()),
            "exp": int(exp.timestamp())
        }
        return jwt.encode(payload=payload, key=config.AUTH_JWT_SECRET,
                          algorithm=config.AUTH_JWT_ALGORITHM)
