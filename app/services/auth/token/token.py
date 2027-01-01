from typing import TYPE_CHECKING
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_refresh_tokens_model, oauth_access_tokens_model, oauthclient_model, devices_model
from core import logger, InvalidTokenError, config
from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate, RefreshTokenCheck
from services.auth.token.refresh import family_revocation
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
            # SECURITY: a régi refresh token igénylése (validáció + visszavonás) egyetlen
            # tranzakcióban, SELECT ... FOR UPDATE sorzárral történik, így párhuzamos
            # beváltás sem eredményezhet dupla token-kiadást (rotation race).
            user_id, old_access_token_id, family_id = self.__claim_old_refresh_token()
            self.user_id = user_id
            self.family_id = family_id
            self.__revoke_access_token(old_access_token_id)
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
                message="Érvénytelen access token válasz.",
                extra={})
        return None

    def __refresh_token_check(self) -> bool | None:
        if RefreshTokenCheck(ip=self.ip, refresh_token=self.user.refresh_token, strict=False)():
            logger.auth(self.ip, {"event": "RefreshTokenCheck"}, "A refresh token érvényes.")
            return True
        else:
            raise InvalidTokenError(
                ip=self.ip, message="A refresh token érvénytelen.", extra={})

    def __claim_old_refresh_token(self) -> tuple[UUID, UUID, UUID | None]:
        """A régi refresh token atomikus igénylése: sorzár (FOR UPDATE), validáció,
        majd visszavonás egyetlen tranzakcióban. Reuse (már visszavont token újbóli
        bemutatása) esetén a sorzár feloldása UTÁN a teljes family visszavonása +
        security-log, majd elutasítás (deadlock-mentesen).

        Visszatérés: (user_id, régi access_token_id, family_id).
        """
        token_id = hashlib.sha512(self.user.refresh_token.encode()).hexdigest()
        now = datetime.datetime.now(config.Timezone_OBJ)
        reused = False
        reuse_family_id: UUID | None = None
        reuse_user_id: UUID | None = None
        user_id: UUID | None = None
        access_token_id: UUID | None = None
        family_id: UUID | None = None
        with SessionLocal() as Session:
            old_db_refresh_token = Session.query(
                oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                oauth_refresh_tokens_model.OAuthRefreshToken.id == token_id).with_for_update().first()
            if not old_db_refresh_token:
                raise InvalidTokenError(
                    ip=self.ip, message="A refresh token nem található.", extra={})
            if old_db_refresh_token.scopes is not None or old_db_refresh_token.client_id is not None:
                # SECURITY: OAuth-kliensnek kiadott refresh token itt scope nélküli (teljes jogú) tokenre
                # váltódna; csak az /oauth/token válthatja be, ami a klienst és a scope-ot is érvényesíti.
                raise InvalidTokenError(
                    ip=self.ip, message="Ezt a refresh tokent az /oauth/token végponton kell beváltani.", extra={})
            if old_db_refresh_token.session_ended_at is not None:
                raise InvalidTokenError(ip=self.ip, message="A refresh token visszavont.", extra={})
            if old_db_refresh_token.revoked:
                # SECURITY: már rotált (visszavont) refresh token újbóli bemutatása = reuse.
                # A family-visszavonást a sorzár feloldása UTÁN végezzük.
                reused = True
                reuse_family_id = old_db_refresh_token.family_id
                reuse_user_id = old_db_refresh_token.user_id
            else:
                if old_db_refresh_token.expires_at <= now:
                    raise InvalidTokenError(
                        ip=self.ip, message="A refresh token lejárt.", extra={})
                user_id = old_db_refresh_token.user_id
                access_token_id = old_db_refresh_token.access_token_id
                family_id = old_db_refresh_token.family_id
                old_db_refresh_token.revoked = True
                Session.commit()
                logger.auth(self.ip, {"event": "RefreshTokenRevoked", "user_id": str(user_id)}, "A refresh token rotáció során visszavonva.")

        if reused:
            assert reuse_user_id is not None
            family_revocation.revoke_family(self.ip, reuse_family_id, reuse_user_id, token_id)
            raise InvalidTokenError(
                ip=self.ip, message="A refresh token visszavont.", extra={})

        assert user_id is not None and access_token_id is not None
        return user_id, access_token_id, family_id

    def __revoke_access_token(self, db_access_token_id: UUID) -> None:
        """A rotált párhoz tartozó régi access token visszavonása (best-effort cleanup).
        A rotációt már a refresh token igénylése (FOR UPDATE) atomikusan biztosította.
        """
        with SessionLocal() as Session:
            db_access_token = Session.query(
                oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.id == db_access_token_id).with_for_update().first()
            if not db_access_token:
                raise InvalidTokenError(
                    ip=self.ip, message="A access token nem található.", extra={"db_access_token_id": str(db_access_token_id)})
            self.device_id = db_access_token.device_id
            if self.device_id is not None:
                Session.query(devices_model.Devices).filter(devices_model.Devices.id == self.device_id).update(
                    {devices_model.Devices.last_authentication: datetime.datetime.now(config.Timezone_OBJ)},
                    synchronize_session=False)
                Session.commit()
            if not db_access_token.revoked:
                db_access_token.revoked = True
                Session.commit()  # SECURITY: a visszavonás perzisztálódjon
                logger.auth(self.ip, {"event": "AccessTokenRevoked", "db_access_token_id": str(db_access_token_id)}, "A access token visszavonva.")

    def __access_token_create(self) -> dict[str, UUID | str]:
        self.__get_db_client_id()
        access_token = AccessTokenCreate(
            ip=self.ip,
            user_id=self.user_id,
            db_client_id=self.db_client_id,
            return_id=True,
            device_id=self.device_id)
        logger.auth(self.ip, {"event": "AccessTokenCreate", "user_id": str(self.user_id)}, "Access token létrehozva.")
        if isinstance(access_token, dict):
            return access_token
        else:
            raise InvalidTokenError(
                ip=self.ip, message="A generált access token nem érvényes.", extra={})

    def __refresh_token_create(self) -> str:
        refresh_token = RefreshTokenCreate(
            ip=self.ip,
            user_id=self.user_id,
            access_token_id=self.access_token_id,
            family_id=self.family_id)
        logger.auth(self.ip, {"event": "RefreshTokenCreate", "user_id": str(self.user_id)}, "Refresh token létrehozva.")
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
                        ip=self.ip, message="A kliens visszavont.", extra={"client_id": str(self.user.client_id)})
