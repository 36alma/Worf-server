from typing import TYPE_CHECKING
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_refresh_tokens_model, oauth_access_tokens_model, oauthclient_model
from core import logger, InvalidTokenError, config
from core.logger import redact
from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate, RefreshTokenCheck
from uuid import UUID

if TYPE_CHECKING:
    from schemas.IN import UserTokenCreate


class Token_Class():
    """
    Token_Class kezeli a refresh token ellenőrzését és új access/refresh token pár kiadását.

    Példa:
        token_pair = Token_Class(ip="127.0.0.1", user=user_payload)()
        # {'access_token': '...', 'refresh_token': '...'}

    Kivételek:
        InvalidTokenError: ha a refresh vagy access token lejárt, visszavont, érvénytelen vagy nem található.

    Visszatérés:
        dict[str, str]: új access és refresh token pár siker esetén.
    """

    def __init__(self, ip: str, user: "UserTokenCreate") -> None:
        self.user = user
        self.ip = ip

    def __call__(self) -> dict[str, str] | None:
        if self.__refresh_token_check():
            old_db_refresh_token = self.__get_old_refresh_parameter()
            if old_db_refresh_token:
                self.user_id = old_db_refresh_token.user_id
                old_db_access_token = old_db_refresh_token.access_token_id
                if self.__access_token_revoked(old_db_access_token):
                    if self.__refresh_token_revoked(old_db_refresh_token.id):
                        new_access_token_dict = self.__access_token_create()
                        new_access_token_id = new_access_token_dict["id"]
                        new_access_token = new_access_token_dict["access_token"]
                        if isinstance(new_access_token_id, UUID) and isinstance(
                                new_access_token, str):
                            self.access_token_id = new_access_token_id
                            new_refresh_token = self.__refresh_token_create()
                            return {"access_token": new_access_token,
                                    "refresh_token": new_refresh_token}
                        raise InvalidTokenError(
                            ip=self.ip,
                            message=f"(REFRESH_TOKEN:{
                                redact(
                                    str(
                                        old_db_refresh_token.id))}) Érvénytelen access token válasz.")  # SECURITY FIX: VULN-005
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message=f"(REFRESH_TOKEN:{
                                redact(
                                    str(
                                        old_db_refresh_token.id))}) A refresh token visszavont.")  # SECURITY FIX: VULN-005
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message="Érvénytelen munkamenet.")  # SECURITY FIX: VULN-005
        return None

    def __refresh_token_check(self) -> bool | None:
        if RefreshTokenCheck(ip=self.ip, refresh_token=self.user.refresh_token)():
            logger.auth(
                ip=self.ip,
                types="RefreshTokenCheck",
                e=f"(REFRESH_TOKEN:{
                    redact(
                        self.user.refresh_token)}) A refresh token érvényes.")  # SECURITY FIX: VULN-005
            return True
        else:
            raise InvalidTokenError(
                ip=self.ip, message=f"(REFRESH_TOKEN:{
                    redact(
                        self.user.refresh_token)}) A refresh token érvénytelen.")  # SECURITY FIX: VULN-005

    def __get_old_refresh_parameter(self) -> oauth_refresh_tokens_model.OAuthRefreshToken | None:
        with SessionLocal() as Session:
            old_db_refresh_token = Session.query(
                oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == hashlib.sha512(
                    self.user.refresh_token.encode()).hexdigest()).first()
            if old_db_refresh_token:
                if not old_db_refresh_token.revoked:
                    if old_db_refresh_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                        return old_db_refresh_token
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message=f"(REFRESH_TOKEN:{
                                redact(
                                    self.user.refresh_token)}) A refresh token lejárt.")  # SECURITY FIX: VULN-005
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(REFRESH_TOKEN:{
                            redact(
                                self.user.refresh_token)}) A refresh token visszavont.")  # SECURITY FIX: VULN-005
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(REFRESH_TOKEN:{
                        redact(
                            self.user.refresh_token)}) A refresh token nem található.")  # SECURITY FIX: VULN-005

    def __access_token_revoked(self, db_access_token_id: UUID) -> bool:
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.id == db_access_token_id).first()
            if db_access_token:
                if db_access_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                    if not db_access_token.revoked:
                        db_access_token.revoked = True
                        Session.commit()  # SECURITY: a visszavonás perzisztálódjon
                        logger.auth(
                            self.ip,
                            "AccessTokenRevoked",
                            e=f"(REFRESH_TOKEN:{
                                redact(
                                    self.user.refresh_token)}) A access token visszavonva.")  # SECURITY FIX: VULN-005
                        return True
                    else:
                        logger.auth(
                            ip=self.ip,
                            types="AccessTokenRevoked",
                            e=f"(ACCESS_TOKEN:{db_access_token_id}) A access token visszavont.")
                        return True
                else:
                    logger.auth(
                        ip=self.ip,
                        types="AccessTokenRevoked",
                        e=f"(ACCESS_TOKEN:{db_access_token_id}) A access token lejárt.")
                    db_access_token.revoked = True
                    Session.commit()  # SECURITY: a visszavonás perzisztálódjon
                    return True
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(ACCESS_TOKEN:{db_access_token_id}) A access token nem található.")

    def __refresh_token_revoked(self, db_refresh_token_id: str) -> bool:
        with SessionLocal() as Session:
            db_refresh_token = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == db_refresh_token_id).first()
            if db_refresh_token:
                if db_refresh_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                    if not db_refresh_token.revoked:
                        db_refresh_token.revoked = True
                        Session.commit()
                        logger.auth(
                            self.ip,
                            "RefreshTokenRevoked",
                            e=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token visszavonva.")
                        return True
                    else:
                        raise InvalidTokenError(
                            ip=self.ip, message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token visszavont.")
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token lejárt.")
            else:
                raise InvalidTokenError(
                    ip=self.ip, message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token nem található.")

    def __access_token_create(self) -> dict[str, UUID | str]:
        self.__get_db_client_id()
        access_token = AccessTokenCreate(
            ip=self.ip,
            user_id=self.user_id,
            db_client_id=self.db_client_id,
            return_id=True)
        logger.auth(self.ip, "AccessTokenCreate",
                    e=f"(USER_ID:{self.user_id}) Access token létrehozva.")
        if isinstance(access_token, dict):
            return access_token
        else:
            raise InvalidTokenError(
                ip=self.ip, message=f"(ACCESS_TOKEN:{
                    redact(
                        str(access_token))}) A generált access token nem érvényes.")  # SECURITY FIX: VULN-005

    def __refresh_token_create(self) -> str:
        refresh_token = RefreshTokenCreate(
            ip=self.ip,
            user_id=self.user_id,
            access_token_id=self.access_token_id)
        logger.auth(self.ip, "RefreshTokenCreate",
                    e=f"(USER_ID:{self.user_id}) Refresh token létrehozva.")
        return refresh_token

    def __get_db_client_id(self):
        with SessionLocal() as Session:
            db_client = Session.query(oauthclient_model.OAuthClient).filter(
                oauthclient_model.OAuthClient.client_id == self.user.client_id).first()
            if db_client:
                if not db_client.revoked:
                    self.db_client_id = db_client.id
                else:
                    raise InvalidTokenError(
                        ip=self.ip, message=f"(CLIENT_ID:{
                            self.user.client_id}) A kliens visszavont.")
