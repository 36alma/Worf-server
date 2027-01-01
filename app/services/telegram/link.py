from services.audit import writer as audit
from services.audit.actions import AuditAction
from typing import Literal
from uuid import UUID
from models import TelegramLinkToken,user_model
from db.session import SessionLocal
from utils import CheckUserIdExists
from services.minutes.utils.trash import AsAware
from sqlalchemy.exc import IntegrityError
import hashlib
import hmac
import secrets
import string
from datetime import datetime
from core import config,DuplicateEntryError,RecordNotFoundError,SessionExpiredError,UserIsInactive,TokenFraudError,logger,UserFeatureNotEnabledError,UserNotFoundError
import asyncio
from conf.notifiers.structures.auth.telegram_connected import TelegramConnectedNotifier
from conf.notifiers.structures.auth.telegram_disconnected import TelegramDisconnectedNotifier
from services.notifiers.Main.notifiers import Notifiers

# A kód rövid, ezért nem elég a sima hash: kulcs nélkül az adatbázisból kipróbálgatható lenne.
_TOKEN_KEY = hmac.digest(config.DATA_ENCRYPTION_KEY.encode("utf-8"), b"worf-telegram-link-token", "sha256")


def _hash_token(rawsecret: str) -> str:
    """Determinisztikus (kereshető) HMAC a kódból. A sózott Argon2 hash nem lenne visszakereshető."""
    return hmac.new(_TOKEN_KEY, rawsecret.strip().upper().encode("utf-8"), hashlib.sha256).hexdigest()


class TelegramLink():
    def __init__(self,ip:str | bool = False) -> None:
        self._ip = ip

    def createtoken(self,user_id:UUID):
        self._user_id = user_id
        if CheckUserIdExists(user_id=self._user_id,ip=self._ip):
            _rawsecret = self._generate_secret()
            _hash = _hash_token(_rawsecret)
            self._recordtodatabase(_hash)
            logger.info(self._ip, {"user_id": str(user_id)}, "Telegram link token letrehozva.")
            return _rawsecret
        raise UserNotFoundError(
            message="A felhasznalo nem talalhato, token nem hozhato letre.",
            extra={"user_id": str(user_id)},
            ip=self._ip)

    def checktoken(self,telegram_id:int,rawsecret:str):
        _user_id = self._consume_token(hash=_hash_token(rawsecret), telegram_id=telegram_id)
        logger.info(self._ip, {"user_id": str(_user_id), "telegram_id": str(telegram_id)}, "Telegram fiók összekapcsolva.")
        try:
            self._send_connected_notification(user_id=_user_id)
        except Exception as exc:
            # Az összekapcsolás már megtörtént, az értesítés hibája nem teheti sikertelenné.
            logger.error(self._ip, {"user_id": str(_user_id), "error_type": type(exc).__name__},
                         "A Telegram-összekapcsolás értesítése nem ment ki.")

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
                # Felhasználónként egy token lehet: az új kód a régit érvényteleníti. A zár a párhuzamos kéréseket sorolja.
                Session.query(user_model.User.id).filter(
                    user_model.User.id == self._user_id).with_for_update().first()
                Session.query(TelegramLinkToken).filter(
                    TelegramLinkToken.user_id == self._user_id).delete(synchronize_session=False)
                new_TelegramLinkToken = TelegramLinkToken(token=hash,user_id=self._user_id)
                Session.add(new_TelegramLinkToken)

    def _consume_token(self, hash: str, telegram_id: int) -> UUID:
        """Egy tranzakcióban ellenőrzi és elhasználja a tokent, majd a felhasználóhoz köti a Telegram fiókot.

        A sorzár miatt két párhuzamos kérés közül csak az egyik használhatja fel ugyanazt a kódot. Ha az összekapcsolás
        elbukik, a visszagörgetés miatt a kód felhasználatlan marad.
        """
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_token = Session.query(TelegramLinkToken).filter(
                        TelegramLinkToken.token == hash).with_for_update().first()
                    if db_token is None:
                        raise RecordNotFoundError(
                            message="A megadott Telegram link token nem talalhato az adatbazisban.",
                            extra={},
                            ip=self._ip)
                    user_id = db_token.user_id
                    if db_token.used:
                        raise TokenFraudError(
                            message="A Telegram link token mar fel lett hasznalva.",
                            extra={"user_id": str(user_id)},
                            ip=self._ip)
                    now = datetime.now(config.Timezone_OBJ)
                    if AsAware(db_token.expired_at) <= now:
                        raise SessionExpiredError(
                            message="A Telegram link token lejart.",
                            extra={"user_id": str(user_id)},
                            ip=self._ip)
                    if not db_token.user.is_active:
                        raise UserIsInactive(
                            message="A felhasznalo inaktiv, nem kapcsolhato ossze Telegram fiók.",
                            extra={"user_id": str(user_id)},
                            ip=self._ip)
                    db_token.user.telegram_id = telegram_id
                    db_token.used = True
                    db_token.used_at = now
                    # a kérés IP-je a Telegramé, nem a felhasználóé
                    audit.record(Session, AuditAction.ACCOUNT_TELEGRAM_LINKED, actor=user_id, target=user_id,
                                 with_ip=False)
                return user_id
        except IntegrityError:
            raise DuplicateEntryError(
                message="A Telegram fiók mar masik felhasznalohoz van kapcsolva.",
                extra={},
                ip=self._ip)

    def _delete_user_telegramID_in_database(self,user_id:UUID) -> Literal[True] | None:
        with SessionLocal() as Session:
            with Session.begin():
                db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
                if db_user:
                    if db_user.is_active:
                        if isinstance(db_user.telegram_id,int):
                            db_user.telegram_id = None
                            audit.record(Session, AuditAction.ACCOUNT_TELEGRAM_UNLINKED, target=user_id)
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
