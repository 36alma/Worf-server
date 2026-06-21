from schemas.IN import UserLogout
from core import logger
from services.auth.token.access import AccessTokenRevoked, AccessTokenCheck
from services.auth.token.refresh import RefreshTokenRevoked, RefreshTokenCheck
from services.auth.auth_utils import jwttokendecoded
from services.auth.auth_utils import GetUserIdFromJti


class Auth_Logout_Class():
    """
    Kijelentkezés a rendszerből.
    Paraméterek:
        ip: A kérés IP címe.
        user: A kérés adatai.
    Visszatérési érték:
        True: Ha a kijelentkezés sikeres.
        None: Ha a kijelentkezés sikertelen.
    Kivételek:
        InvalidTokenError: Ha a hozzáférési token érvénytelen.
        InvalidTokenError: Ha a frissítő token érvénytelen.
        InvalidTokenError: Ha a hozzáférési token visszavonva.
        InvalidTokenError: Ha a frissítő token visszavonva.
        InvalidTokenError: Ha a hozzáférési token lejárt.
        InvalidTokenError: Ha a frissítő token lejárt.
        InvalidTokenError: Ha a hozzáférési token visszavonva.
        InvalidTokenError: Ha a frissítő token visszavonva.

    Példa:
        logout = Auth_Logout_Class(ip="127.0.0.1",user=UserLogout(access_token="1234567890",refresh_token="1234567890"))()
        if logout == True:
            return True
    """

    def __init__(self, ip: str, user: UserLogout):
        self.ip = ip
        self.user = user

    def __call__(self):
        if self.__validated_access_token(self.user.access_token) == True and self.__validated_refresh_token(
                self.user.refresh_token) == True:
            jti = self.__get_jti(self.user.access_token)
            if jti:
                __access_token_revoked = self.__access_token_revoked(jti)
                __refresh_token_revoked = self.__refresh_token_revoked(self.user.refresh_token)
                if __access_token_revoked == True and __refresh_token_revoked == True:
                    user_id = GetUserIdFromJti(ip=self.ip, jti=jti)()
                    logger.auth(
                        self.ip,
                        types="",
                        e=f"(USER_ID:{user_id}) A felhasználó kijelentkezett.")
                    return True

    def __get_jti(self, access_token: str) -> str | None:
        decode = jwttokendecoded.JWTTokenDecoded(ip=self.ip, token=access_token)
        if decode:
            return decode["jti"]
        return None

    def __access_token_revoked(self, jti: str) -> bool | None:
        if AccessTokenRevoked(ip=self.ip, access_token_jti=jti)() == True:
            return True
        return None

    def __refresh_token_revoked(self, refresh_token: str) -> bool | None:
        if RefreshTokenRevoked(ip=self.ip, refresh_token=refresh_token)() == True:
            return True
        return None

    def __validated_access_token(self, jti: str) -> bool | None:
        if AccessTokenCheck(ip=self.ip, access_token=jti)() == True:
            return True
        return None

    def __validated_refresh_token(self, refresh_token: str) -> bool | None:
        if RefreshTokenCheck(ip=self.ip, refresh_token=refresh_token)() == True:
            return True
        return None
