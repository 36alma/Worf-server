from services.auth.auth_utils import jwttokendecoded
from core import AuthenticationError
from core.logger import redact
from uuid import UUID
from services.auth.token.access.accesscheck import AccessTokenCheck


class AccessTokenUserID():
    """
    Kinyeri az access tokenben tárolt `user_id` mezőt és `UUID` típusként adja vissza.

    Használat:
        Ez az osztály konstruktor-szerűen hívható:
        `AccessTokenUserID(ip=..., access_token=...)`.

    Returns:
        UUID: A tokenből kinyert, érvényes `user_id`.

    Raises:
        AuthenticationError:
            - Ha a token érvénytelen.
            - Ha a payload nem tartalmaz `user_id` mezőt.
            - Ha a `user_id` nem konvertálható `UUID` típusra.

    Example:
        ```python
        from services.auth.token.access import AccessTokenUserID

        user_id = AccessTokenUserID(
            ip="203.0.113.10",
            access_token="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9....",
        )
        print(user_id)
        ```
    """
    def __new__(cls, ip: str, access_token: str):  # type: ignore[misc]
        AccessTokenCheck(ip=ip, access_token=access_token)()  # SECURITY FIX: VULN-001
        payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=access_token)
        # OAuth 2.1: a `sub` a szabványos subject; a `user_id` back-compat fallback.
        subject = payload.get("sub") or payload.get("user_id") if payload else None
        if payload and subject:
            try:
                return UUID(str(subject))
            except (ValueError, TypeError):
                raise AuthenticationError(
                    ip=ip, message=f"(ACCESS_TOKEN:{
                        redact(access_token)}) A hozzáférési token subject mezője érvénytelen.")  # SECURITY FIX: VULN-005
        raise AuthenticationError(
            ip=ip, message=f"(ACCESS_TOKEN:{
                redact(access_token)}) A hozzáférési token érvénytelen vagy nem tartalmaz user_id-t.")  # SECURITY FIX: VULN-005
