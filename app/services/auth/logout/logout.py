from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
import hashlib
from typing import Any
from uuid import UUID

from schemas.IN import UserLogout
from core import config, logger
from core.errorhandel import InvalidTokenError
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from services.auth.token.access import AccessTokenRevoked, AccessTokenCheck
from services.auth.token.refresh import RefreshTokenRevoked, RefreshTokenCheck
from services.auth.auth_utils import jwttokendecoded
from services.auth.token.refresh.family_revocation import revoke_family_tokens


class Auth_Logout():
    """
    Kijelentkezés a rendszerből: az access ÉS a refresh token is kötelező, mindkettő visszavonásra kerül.
    Ha az access token már lejárt (de az aláírása érvényes), nincs mit visszavonni rajta,
    ilyenkor is kijelentkezünk: a (még érvényes) refresh token visszavonásra kerül.
    Paraméterek:
        ip: A kérés IP címe.
        user: A kérés adatai.
    Visszatérési érték:
        True: Ha a kijelentkezés sikeres.
    Kivételek:
        InvalidTokenError: Ha a refresh token nem található, lejárt vagy visszavont.
        InvalidTokenError: Ha az access token aláírása érvénytelen, vagy az érvényes access token visszavont.

    Példa:
        logout = Auth_Logout(ip="127.0.0.1",user=UserLogout(access_token="1234567890",refresh_token="1234567890"))()
        if logout:
            return True
    """

    def __init__(self, ip: str, user: UserLogout):
        self.ip = ip
        self.user = user

    def __call__(self) -> bool:
        # A visszavonás előtt minden ellenőrzés lefut, hogy ne maradjon félig kijelentkeztetett állapot.
        if not RefreshTokenCheck(ip=self.ip, refresh_token=self.user.refresh_token)():
            raise InvalidTokenError(message="Kijelentkezés: érvénytelen refresh token.", extra={"types":"Auth_Logout"}, ip=self.ip)
        payload = jwttokendecoded.JWTTokenDecoded(
            ip=self.ip, token=self.user.access_token, verify_exp=False)
        if not payload or not payload.get("jti"):
            raise InvalidTokenError(message="Kijelentkezés: a hozzáférési token nem dekódolható.", extra={"types":"Auth_Logout"}, ip=self.ip)
        jti = payload["jti"]
        access_expired = self.__is_expired(payload)
        if not access_expired and not AccessTokenCheck(ip=self.ip, access_token=self.user.access_token)():
            raise InvalidTokenError(message="Kijelentkezés: érvénytelen hozzáférési token.", extra={"types":"Auth_Logout"}, ip=self.ip)

        user_id, family_id = self.__refresh_owner()
        if not access_expired and not AccessTokenRevoked(ip=self.ip, access_token_jti=jti)():
            raise InvalidTokenError(message="Kijelentkezés: az access token visszavonása sikertelen.", extra={"types":"Auth_Logout"}, ip=self.ip)
        if not RefreshTokenRevoked(ip=self.ip, refresh_token=self.user.refresh_token)():
            raise InvalidTokenError(message="Kijelentkezés: a refresh token visszavonása sikertelen.", extra={"types":"Auth_Logout"}, ip=self.ip)
        # A munkamenet teljes rotációs láncának lezárása (esetleg élve maradt tagok is).
        revoke_family_tokens(family_id, hashlib.sha512(self.user.refresh_token.encode()).hexdigest())

        logger.auth(self.ip, {"types":"Auth_Logout","access_expired": access_expired, "user_id": str(user_id)},
                    "A felhasználó kijelentkezett.")
        self.__security_log(user_id)
        if isinstance(user_id, UUID):
            audit.record_done(AuditAction.AUTH_LOGOUT, actor=user_id, target=user_id)
        return True

    @staticmethod
    def __is_expired(payload: dict[str, Any]) -> bool:
        exp = payload.get("exp")
        if exp is None:
            return False
        return datetime.datetime.fromtimestamp(exp, config.Timezone_OBJ) <= datetime.datetime.now(config.Timezone_OBJ)

    def __refresh_owner(self) -> tuple[object, UUID | None]:
        with SessionLocal() as Session:
            row = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == hashlib.sha512(
                    self.user.refresh_token.encode()).hexdigest()).first()
            return (row.user_id, row.family_id) if row else (None, None)

    def __security_log(self, user_id: object) -> None:
        """Security-audit bejegyzés; sosem buktatja el a kijelentkezést."""
        from core.security.account_protection.log.accountsecuritylogs import (
            AccountSecurityLogsService)
        try:
            AccountSecurityLogsService(
                ip=self.ip, user_id=str(user_id),
                action="LOGOUT_SUCCESS", reason="TOKEN_REVOKED", type="SUCCESS")()
        except Exception as exc:  # noqa: BLE001 - a security-log hibája ne dobja el a választ
            logger.error(self.ip, {"types":"Auth_Logout","error_type": type(exc).__name__,"error_message": str(exc)}, "Logout security-log hiba.")
