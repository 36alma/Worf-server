import jwt
from core import logger, config
from core.logger import redact


class JWTTokenDecoded():
    """Objektum, amely a JWT token érvényességét ellenőrzi.

    Paraméterek:
        ip: A kérés IP címe.
        token: A JWT token.

    Visszatérési érték:
        A JWT token érvényességének ellenőrzése.

    Kivételek:
        jwt.ExpiredSignatureError: Ha a JWT token lejárt.
        jwt.InvalidTokenError: Ha a JWT token érvénytelen.

    Példa:
        jwt_token_decoded = JWTTokenDecoded(ip="127.0.0.1",token="1234567890")
        if jwt_token_decoded:
            return jwt_token_decoded
    """
    def __new__(cls, ip: str, token: str | bytes):  # type: ignore[misc]
        try:
            # OAuth 2.1: a resource server csak a saját `aud`-jára és `iss`-ére kiállított
            # tokent fogadja el (RFC 8707). Minden kiadott access token tartalmazza ezeket.
            decode = jwt.decode(
                jwt=token,
                key=config.AUTH_JWT_SECRET,
                algorithms=[
                    config.AUTH_JWT_ALGORITHM],
                audience=config.OAUTH_RESOURCE_URI,
                issuer=config.OAUTH_ISSUER)
            return decode
        except jwt.ExpiredSignatureError:
            logger.auth(ip=ip, types="JWTTokenDecoded",
                        e=f"[{redact(str(token))}] A token lejárt ")  # SECURITY FIX: VULN-005
        except jwt.InvalidTokenError:
            logger.auth(ip=ip, types="JWTTokenDecoded",
                        e=f"[{redact(str(token))}] Érvénytelen token!")  # SECURITY FIX: VULN-005
