from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.notifiers.Main.notifiers import Notifiers
from db.session import SessionLocal
from models import user_model, devices_model, oauthclient_model
import uuid6
import hashlib
import datetime
from uuid import UUID
# NOTE: a kliens auto-regisztráció megszűnt (SECURITY), így a `secrets` és a
# `sqlalchemy.exc.IntegrityError` importok feleslegessé váltak és eltávolításra kerültek.
from core import config, logger, RecordNotFoundError, InvalidTokenError, passwordmanger, InvalidClientError, AppError, MissingPrerequisites
from services.auth.auth_utils import DeviceCheck
from typing import Optional
from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate
from conf.notifiers.structures import NewDevice, LoginNotifier
import asyncio
import threading


class LoginHandel():
    """
    Bejelentkezési folyamatot kezelő osztály:
    - eszköz meglétének ellenőrzése (trusted/safe device)
    - eszköz rögzítése vagy frissítése
    - új eszköz értesítő küldése szükség esetén
    - login értesítő küldése
    - access és refresh token generálása
    """

    def __init__(self, ip: str, device_type: str, safe_device: bool, user_id: UUID,
                 client_id: str, client_secret: str, device_token: Optional[str] = None,
                 device_name: Optional[str] = None) -> None:
        logger.debug(False, {"types":"LoginHandel"}, "LoginHandel inicializálva.")
        self.device_type = device_type
        self.safe_device = safe_device
        self.ip = ip
        self.user_id = user_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.device_token = device_token
        self.device_name = device_name
        self.device_id: UUID | None = None
        self.fullname = self.__get_user_fullname()
        self.client_db_id: UUID | None = None
        self.access_token_id: UUID | None = None

    def __call__(self):
        """
        Fő végrehajtás: eszköz vizsgálat/frissítés, értesítések küldése, tokenek létrehozása.
        """
        if self.__client_id_is_exits():
            temp_client_id = self.__client_id_get()
            if isinstance(temp_client_id, UUID):
                logger.debug(self.ip, {"types":"LoginHandel"}, "Kliens azonosító sikeresen meghatározva.")
                self.client_db_id = temp_client_id
        else:
            raise InvalidClientError(
                ip=self.ip, message="Ismeretlen vagy nem regisztrált kliens.", extra={"types":"LoginHandel"})

        device_exits: bool = self.__device_is_exists()
        if device_exits:
            logger.auth(self.ip, {"types":"LoginHandel","event": "DeviceUpdate","user_id":self.user_id}, "Eszköz frissítve.")
            self.__device_update()
        else:
            logger.auth(self.ip, {"types":"LoginHandel","event": "DeviceSave","user_id":self.user_id}, "Eszköz létrehozva.")
            self.__device_save()

        if isinstance(self.client_db_id, UUID):
            self.access_token = self.__access_token_create()
            if not device_exits:
                self.__send_new_device_message()
            self.__send_login_message()
            self.refresh_token = self.__refresh_token_create()
            # a token kiadása előtt: naplózatlan belépés nincs
            audit.record_now(AuditAction.AUTH_LOGIN, actor=self.user_id, target=self.user_id)
            logger.auth(self.ip, {"types":"LoginHandel","event": "LoginSuccess","user_id":self.user_id}, "Bejelentkezés sikeres.")
            if isinstance(self.access_token, str) and isinstance(
                    self.refresh_token, str):  # pyright: ignore[reportUnnecessaryIsInstance]
                tokens = {"access_token": self.access_token, "refresh_token": self.refresh_token}
                if self.safe_device and not device_exits:
                    tokens["device_token"] = self.raw_name  # csak most látszik, az adatbázisban a lenyomata van
                return tokens
            else:
                raise AppError(
                    ip=self.ip, message="Access vagy refresh token generálása sikertelen.", extra={"types":"LoginHandel","user_id":self.user_id})
        else:
            raise MissingPrerequisites(
                ip=self.ip, message="A kliens azonosító meghatározása nem sikerült.", extra={"types":"LoginHandel","user_id":self.user_id})

    def __device_is_exists(self) -> bool:
        """
        Ellenőrzi, hogy a megadott eszköz token létezik-e és a userhez tartozik-e.
        """
        if self.device_token:
            self.device_check = DeviceCheck(
                ip=self.ip,
                device_token=self.device_token,
                user_id=self.user_id)
            if self.device_check():
                return True
            else:
                return False
        else:
            return False

    def __device_save(self):
        """
        Új eszköz létrehozása és mentése (random név hash-elt formában).
        """
        self.raw_name = str(uuid6.uuid7())
        name = hashlib.sha256(self.raw_name.encode('utf-8')).hexdigest()
        with SessionLocal() as Session:
            device = devices_model.Devices(
                name=name,
                type=self.device_type,
                label=self.device_name,
                safe_device=self.safe_device,
                ip_address=None,  # GDPR: nyílt IP-t nem tárolunk
                last_authentication=datetime.datetime.now(
                    config.Timezone_OBJ),
                user_id=self.user_id)
            Session.add(device)
            Session.commit()
            self.device_id = device.id
            logger.auth(self.ip, {"types":"LoginHandel","event": "DeviceSave","user_id":self.user_id}, "Eszköz létrehozva az adatbázisban.")

    def __device_update(self):
        """
        Létező eszköz utolsó bejelentkezési idejének frissítése.
        """
        with SessionLocal() as Session:
            device = Session.query(devices_model.Devices).filter(
                devices_model.Devices.name == hashlib.sha256(str(self.device_token).encode()).hexdigest()).first()
            if device:
                device.last_authentication = datetime.datetime.now(config.Timezone_OBJ)
                if self.device_name:
                    device.label = self.device_name
                self.device_id = device.id
                Session.commit()
            else:
                raise RecordNotFoundError(
                    message="A megadott eszköz token nem található.",
                    extra={},
                    ip=self.ip)

    def __access_token_create(self):
        """
        Access token generálása és azonosítójának eltárolása.
        """
        if isinstance(self.client_db_id, UUID):
            access_token = AccessTokenCreate(
                ip=self.ip,
                user_id=self.user_id,
                db_client_id=self.client_db_id,
                return_id=True,
                device_id=self.device_id)
            if isinstance(access_token, dict):
                access_token_id = access_token.get("id")
                jti = access_token.get("access_token")
                if isinstance(access_token_id, UUID) and isinstance(jti, str):
                    self.access_token_id = access_token_id
                    return jti
                else:
                    raise InvalidTokenError(
                        message="A generált access token nem érvényes.",
                        extra={},
                        ip=self.ip)
            else:
                raise InvalidTokenError(
                    message="A generált access token nem érvényes.",
                    extra={},
                    ip=self.ip)
        else:
            raise AppError(
                ip=self.ip, message="A kliens azonosító meghatározása sikertelen.", extra={})

    def __refresh_token_create(self):
        """
        Refresh token generálása az előzőleg létrehozott access token azonosítójával.
        A natív login egy friss `family_id`-t gyökereztet, hogy a rotációs láncon a
        reuse-detektálás (family-visszavonás) működjön.
        """
        logger.debug(self.ip, {"types":"LoginHandel","user_id":self.user_id,"access_token_id":self.access_token_id}, "Refresh token létrehozása az access token azonosítójával.")
        if isinstance(self.access_token_id, UUID):
            refresh_token = RefreshTokenCreate(
                ip=self.ip,
                user_id=self.user_id,
                access_token_id=self.access_token_id,
                family_id=uuid6.uuid7())
            return refresh_token

    def __get_user_fullname(self):
        """
        Felhasználó teljes nevének lekérése; hiba, ha nincs vagy a felhasználó nem található.
        """
        with SessionLocal() as Session:
            user = Session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if user:
                if user.full_name is not None:
                    return user.full_name
                else:
                    raise RecordNotFoundError(
                        message="A megadott felhasználónak nincs teljes néve.",
                        extra={"types":"LoginHandel","user_id":self.user_id},
                        ip=self.ip)
            else:
                raise RecordNotFoundError(
                    message="A megadott felhasználó nem található.",
                    extra={"types":"LoginHandel","user_id":self.user_id},
                    ip=self.ip)

    def __send_new_device_message(self):
        """
        Új eszköz regisztrációjáról értesítés küldése (mail/push/telegram).
        """
        new_device_message = NewDevice(
            receiver_user_id=self.user_id,
            ip=self.ip,
            device_type=self.device_type,
            fullname=self.fullname)
        notifiers = Notifiers(
            ip=self.ip,
            types=[
                "mail",
                "push",
                "telegram"],
            message_obj=new_device_message,
            access_token=self.access_token)

        def run():
            asyncio.run(notifiers())
        thread = threading.Thread(target=run, daemon=True)
        thread.start()

    def __send_login_message(self):
        """
        Bejelentkezésről értesítés küldése (mail/push/telegram).
        """
        new_login_message = LoginNotifier(
            recipients_id=self.user_id,
            username=self.fullname,
            ip=self.ip,
            device=self.device_type,
            date=datetime.datetime.now(
                config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S"))
        notifiers = Notifiers(
            ip=self.ip,
            types=[
                "mail",
                "push",
                "telegram"],
            message_obj=new_login_message,
            access_token=self.access_token)
        asyncio.run(notifiers())

    def __client_id_is_exits(self) -> bool:
        with SessionLocal() as Session:
            db_client = Session.query(
                oauthclient_model.OAuthClient).filter(
                ~oauthclient_model.OAuthClient.revoked,
                oauthclient_model.OAuthClient.client_id == self.client_id).first()
            logger.debug(self.ip, {"types":"LoginHandel","event": "ClientLookup", "found": db_client is not None}, "OAuth kliens lekérdezés lefutott.")
            if db_client:
                return True
            else:
                return False

    def __client_id_get(self) -> UUID | None:
        with SessionLocal() as Session:
            db_client = Session.query(oauthclient_model.OAuthClient).filter(
                oauthclient_model.OAuthClient.client_id == self.client_id).first()
            if db_client:
                client_secret_check_result = passwordmanger.Check(
                    db_client.secret, self.client_secret)
                if client_secret_check_result:
                    db_client_id = db_client.id
                    return db_client_id
                else:
                    raise InvalidClientError(
                        ip=self.ip, message="A megadott client_secret érvénytelen.", extra={"types":"LoginHandel","client_id":self.client_id})
            raise RecordNotFoundError(
                ip=self.ip, message="A megadott client_id nem található.", extra={"types":"LoginHandel","client_id":self.client_id})
