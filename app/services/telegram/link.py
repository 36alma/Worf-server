from typing import Literal
from uuid import UUID
from models import TelegramLinkToken,user_model
from db.session import SessionLocal
from utils import CheckUserIdExists
from core.security.password_hash import PasswordManger
import secrets
import string
from datetime import datetime
from core import config,RecordNotFoundError,SessionExpiredError,UserIsInactive,TokenFraudError,logger,UserFeatureNotEnabledError,UserNotFoundError
import asyncio
from conf.notifiers.structures.auth.telegram_connected import TelegramConnectedNotifier
from conf.notifiers.structures.auth.telegram_disconnected import TelegramDisconnectedNotifier
from services.notifiers.Main.notifiers import Notifiers

class TelegramLink():
    def __init__(self,ip:str | bool = False) -> None:
        self._ip = ip

    def createtoken(self,user_id:UUID):
        self._user_id = user_id
        if CheckUserIdExists(user_id=self._user_id,ip=self._ip):
            _rawsecret = self._generate_secret()
            _hash = PasswordManger().Hasher(_rawsecret)
            self._recordtodatabase(_hash)
            logger.info(self._ip, {"user_id": str(user_id)}, "Telegram link token letrehozva.")
            return _rawsecret
        raise UserNotFoundError(
            message="A felhasznalo nem talalhato, token nem hozhato letre.",
            extra={"user_id": str(user_id)},
            ip=self._ip)

    def checktoken(self,telegram_id:int,rawsecret:str):
        _hash = PasswordManger().Hasher(rawsecret)
        _user_id = self._checkindatabasetoken(hash=_hash)
        if _user_id:
            self._update_user_telegramID_in_database(user_id=_user_id,telegram_id=telegram_id)
            logger.info(self._ip, {"user_id": str(_user_id), "telegram_id": str(telegram_id)}, "Telegram fiók összekapcsolva.")
            self._send_connected_notification(user_id=_user_id)

    def delete(self,user_id:UUID):
        if self._delete_user_telegramID_in_database(user_id=user_id):
            logger.info(self._ip, {"user_id": str(user_id)}, "Telegram fiók leválasztva.")
            self._send_disconnected_notification(user_id=user_id)

    def _send_connected_notification(self, user_id: UUID):
        notifier = TelegramConnectedNotifier(receiver_user_id=user_id)
        notifiers = Notifiers(ip=self._ip, types=["mail", "push", "telegram"], message_obj=notifier)
        asyncio.run(notifiers())

    def _send_disconnected_notification(self, user_id: UUID):
        notifier = TelegramDisconnectedNotifier(receiver_user_id=user_id)
        notifiers = Notifiers(ip=self._ip, types=["mail", "push"], message_obj=notifier)
        asyncio.run(notifiers())

    def _generate_secret(self,length: int = 6) -> str:
        chars = string.ascii_uppercase + string.digits
        return ''.join(secrets.choice(chars) for _ in range(length))

    def _recordtodatabase(self,hash:str):
        with SessionLocal() as Session:
            with Session.begin():
                new_TelegramLinkToken = TelegramLinkToken(token=hash,user_id=self._user_id)
                Session.add(new_TelegramLinkToken)

    def _checkindatabasetoken(self,hash:str):
        with SessionLocal() as Session:
            with Session.begin():
                db_token = Session.query(TelegramLinkToken).filter(TelegramLinkToken.token == hash).first()
                if db_token:
                    if db_token.expired_at > datetime.now(config.Timezone_OBJ):
                        if db_token.used == False:
                            return db_token.user_id
                        else:
                            raise TokenFraudError(
                                message="A Telegram link token mar fel lett hasznalva.",
                                extra={"user_id": str(db_token.user_id)},
                                ip=self._ip)
                    else:
                        raise SessionExpiredError(
                            message="A Telegram link token lejart.",
                            extra={"user_id": str(db_token.user_id)},
                            ip=self._ip)
                else:
                    raise RecordNotFoundError(
                        message="A megadott Telegram link token nem talalhato az adatbazisban.",
                        extra={},
                        ip=self._ip)

    def _update_user_telegramID_in_database(self,user_id:UUID,telegram_id:int):
        with SessionLocal() as Session:
            with Session.begin():
                db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
                if db_user:
                    if db_user.is_active:
                        db_user.telegram_id = telegram_id
                    else:
                        raise UserIsInactive(
                            message="A felhasznalo inaktiv, nem kapcsolhato ossze Telegram fiók.",
                            extra={},
                            ip=self._ip)
                else:
                    raise UserNotFoundError(
                        message="A felhasznalo nem talalhato az adatbazisban, Telegram fiók nem kapcsolhato ossze.",
                        extra={"user_id": str(user_id)},
                        ip=self._ip)


    def _delete_user_telegramID_in_database(self,user_id:UUID) -> Literal[True] | None:
        with SessionLocal() as Session:
            with Session.begin():
                db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
                if db_user:
                    if db_user.is_active:
                        if isinstance(db_user.telegram_id,int):
                            db_user.telegram_id = None
                            return True
                        else:
                            raise UserFeatureNotEnabledError(
                                message="A Telegram funkcio nincs engedelyezve a felhasznalonak.",
                                extra={"user_id": str(user_id)},
                                feature="telegram",
                                ip=self._ip)
                    else:
                        raise UserIsInactive(
                            message="A felhasznalo inaktiv, nem valaszthato le a Telegram fiók.",
                            extra={},
                            ip=self._ip)
                else:
                    raise UserNotFoundError(
                        message="A felhasznalo nem talalhato az adatbazisban.",
                        extra={"user_id": str(user_id)},
                        ip=self._ip)
