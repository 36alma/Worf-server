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

    A generált payload dict felépítése (OAuth 2.1 kompatibilis claimek):
        {
            "sub": str,        # subject = felhasználó azonosítója (OAuth szabvány)
            "user_id": str,    # DEPRECATED back-compat (accessuserid); a `sub` váltja le
            "jti": str,        # egyedi token azonosító (JTI)
            "iat": int,        # kiállítás ideje (Unix ts)
            "exp": int,        # lejárat ideje (Unix ts)
            # opcionális OAuth claimek, ha meg vannak adva:
            "iss": str, "aud": str, "scope": str, "client_id": str, "act": dict
        }
    """
    def __new__(cls, user_id: UUID, jti: str, days: int = 0, seconds: int = 0, microseconds: int = 0, milliseconds: int = 0, minutes: int = 0, hours: int = 0, weeks: int = 0,  # type: ignore[misc]
                iss: str | None = None, aud: str | None = None, scope: str | None = None,
                client_id: str | None = None, act: dict | None = None):
        now = datetime.datetime.now(config.Timezone_OBJ)
        exp = now + datetime.timedelta(days=days, seconds=seconds, microseconds=microseconds,
                                       milliseconds=milliseconds, minutes=minutes, hours=hours, weeks=weeks)
        payload: dict[str, object] = {
            "sub": str(user_id),
            "user_id": str(user_id),  # DEPRECATED back-compat, a `sub` váltja le
            "jti": jti,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
        if iss is not None:
            payload["iss"] = iss
        if aud is not None:
            payload["aud"] = aud
        if scope is not None:
            payload["scope"] = scope
        if client_id is not None:
            payload["client_id"] = str(client_id)
        if act is not None:
            payload["act"] = act
        return jwt.encode(payload=payload, key=config.AUTH_JWT_SECRET,
                          algorithm=config.AUTH_JWT_ALGORITHM)
