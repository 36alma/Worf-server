from typing import Any, Awaitable, Mapping, Optional, TypeAlias
from uuid import UUID
from db.session import SessionLocal
from conf.notifiers.structures import __all__, base
from core import logger, UserNotFoundError, UserIsInactive, ValidationError, MissingPrerequisites, FileError, FileAccessError, FileFormatError
from models import user_model, push_tokens_model
from services.notifiers.Mail import MailSend
from services.notifiers.Main.recipients import ChannelRecipients, ResolveRecipients
from services.notifiers.Push import PushSend
from services.notifiers.inbox.create import CreateInboxItems
from services.telegram import send_message_dm
from pathlib import Path
import json
import asyncio
from jinja2 import Environment, StrictUndefined, select_autoescape

JsonValue: TypeAlias = (
    str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
)
supported_types: list[str] = ["mail", "push", "telegram", "inbox"]


class Notifiers():
    """
    Többcsatornás értesítő (mail / push / Telegram / alkalmazáson belüli inbox).

    Használat:
    - Állíts össze egy `BaseNotifier`-ből származtatott objektumot, ahol a `Type`
      értéke szerepel a `services.notifiers.structures.__all__` listában.
    - Add meg a csatornákat `types=["mail"]`, `["push"]`, `["telegram"]` vagy ezek
      kombinációjával (a `supported_types` ellenőrzés lefut).
    - A címzettek felhasználóazonosítóit a `message_obj.receiver_user_id` tartalmazza;
      push/Telegram esetén ez alapján keres tokeneket/telegram id-ket.

    Példa:
    ```python
        msg = MyNotifier(receiver_user_id=["user-uuid"], data={"name": "Anna"})
        notifier = Notifiers(ip="1.2.3.4", types=["mail", "push"], message_obj=msg, access_token=None)
        await notifier()
    ```
    Az `ip` csak naplózásnál/kivételnél szerepel.

    Az osztály ellenőrzi a csatorna feltételeit és a sablonfájlok meglétét, majd a
    címzetteket csatornánként feloldja (`ResolveRecipients`: aktív felhasználók, a kiváltó
    kihagyása, csoportjogosultság, felhasználói kivételek). Ha a típus `inbox_mode`-os,
    előbb szinkron létrehozza az inbox-elemeket (egy SMTP/Expo-hiba így nem viszi el), majd
    a külső csatornákat párhuzamosan küldi.
    """

    def __init__(self, ip: str | bool = False, *,
                 types: list[str], message_obj: base.BaseNotifier, access_token: Optional[str] = None):
        self.access_token = access_token
        self.ip = ip
        self.user_id = message_obj.receiver_user_id
        self.types = types
        self.message_obj = message_obj
        self.checkuser = self.__checkuserid()
        self.checktypes = self.__chechksupported_types()
        self.env = Environment(undefined=StrictUndefined,
                               autoescape=select_autoescape(["html", "xml"]))
        self.recipients = ChannelRecipients()

    async def __call__(self):
        try:
            if self.checkuser and self.checktypes and self.__checksupported_obj_types():
                self.recipients = ResolveRecipients(
                    ip=self.ip, message_obj=self.message_obj, channels=self.__channels())()
                self.__inbox()
                tasks: list[Awaitable[None]] = []
                if "mail" in self.types:
                    tasks.append(self.__email())
                if "push" in self.types:
                    tasks.append(self.__push())
                if "telegram" in self.types:
                    tasks.append(self.__telegram())
                if tasks:
                    results: list[BaseException | None] = await asyncio.gather(
                        *tasks, return_exceptions=True
                    )
                    for result in results:
                        if isinstance(result, BaseException):
                            raise result
        except FileNotFoundError as e:
            missing_file = e.filename or str(e)
            logger.error(self.ip, f"(USER_ID:{self.user_id}) Missing file: {missing_file}")
            raise FileError(
                message=f"(USER_ID:{
                    self.user_id}) Missing file: {missing_file}",
                ip=self.ip) from e

    def __channels(self) -> list[str]:
        channels = [name for name in self.types if name != "inbox"]
        if self.message_obj.inbox_mode:
            channels.append("inbox")
        return channels

    def __inbox(self) -> None:
        if not self.message_obj.inbox_mode or not self.recipients.inbox:
            return
        try:
            CreateInboxItems(self.ip, self.message_obj, self.recipients.inbox)
        except Exception as e:
            # Az inbox hibája nem akadályozhatja a többi csatornát.
            logger.error(self.ip, e=f"(TYPE:{self.message_obj.Type}) Inbox-elemek létrehozása sikertelen. {e}")

    def __checkuserid(self):
        # Egyetlen címzettnél (auth-folyamatok) a hiányzó/inaktív felhasználó hiba. Listánál (csoportos
        # értesítés) nem: a `ResolveRecipients` egyenként szűri ki őket, így egy inaktív tag miatt nem marad
        # ki az egész csoport.
        if isinstance(self.user_id, list):
            return True
        with SessionLocal() as Session:
            db_user = Session.query(
                user_model.User).filter(
                user_model.User.id == self.user_id).first()
            if db_user is None:
                raise UserNotFoundError(
                    ip=self.ip, message=f"(USER_ID:{self.user_id}) A felhasználó nem található.")
            if not db_user.is_active:
                raise UserIsInactive(
                    ip=self.ip, message=f"(USER_ID:{self.user_id}) A felhasználó inaktív.")
        return True

    def __chechksupported_types(self):
        for user_types in self.types:
            if user_types in supported_types:
                continue
            else:
                raise ValidationError(ip=self.ip, message=f"(USER_ID:{self.user_id}) ")
        if "inbox" in self.types and not self.message_obj.inbox_mode:
            raise MissingPrerequisites(
                ip=self.ip, message=f"(USER_ID:{self.user_id}) Inbox értesítés nincs engedélyezve.")
        return True

    def __checkpath(self, root: str, filename: str) -> bool:
        file_path = Path.cwd() / root / filename
        return file_path.is_file()

    def __checksupported_obj_types(self):
        if self.message_obj.Type in __all__:
            return True
        else:
            logger.error(
                ip=self.ip, e=f"(USER_ID:{
                    self.user_id}) Nem támogatott értesítési objektum típus: {
                    self.message_obj.Type}")
            raise ValidationError(
                ip=self.ip, message=f"(USER_ID:{
                    self.user_id}) Nem támogatott értesítési objektum típus: {
                    self.message_obj.Type}")

    def __telegramloadtemplate(self):
        file_path: str = f"{
            self.message_obj.telegram_template_root}/{
            self.message_obj.telegram_template_file}"
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                self.telegram_template_text = json.load(f)
                logger.debug(ip=self.ip, e=f"(FILE:{file_path}) Telegram sablon megnyitva.")
        except json.JSONDecodeError as e:
            logger.debug(ip=self.ip, e=f"(FILE:{file_path}) {e}")
            raise FileFormatError(
                ip=self.ip,
                message=f"(FILE:{file_path}) A Telegram sablon fájl formátuma hibás.",
            )

    def __telegramrendervalue(self, value: JsonValue, context: Mapping[str, Any]) -> JsonValue:
        if isinstance(value, str):
            return self.env.from_string(value).render(**context)
        if isinstance(value, list):
            return [self.__telegramrendervalue(v, context) for v in value]
        if isinstance(value, dict):
            return {k: self.__telegramrendervalue(v, context) for k, v in value.items()}
        return value

    def __telegramrender(self, data: JsonValue, context: Mapping[str, Any]):
        rendered = self.__telegramrendervalue(data, context)
        return json.dumps(rendered, ensure_ascii=False, indent=2)

    def __telegramjsonaddnewline(self):
        for row in self.telegramjson:
            row += "\n"

    def __telegramgeneratestr(self):
        return "".join(self.telegramjson)

    def __telegram_ids(self, user_ids: list[UUID]) -> list[int]:
        if not user_ids:
            return []
        with SessionLocal() as Session:
            rows = Session.query(user_model.User.id, user_model.User.telegram_id).filter(
                user_model.User.id.in_(user_ids),
                user_model.User.is_active.is_(True),
            ).all()
        telegram_ids: list[int] = []
        for user_id, telegram_id in rows:
            if telegram_id is None:
                logger.warning(self.ip, e=f"(USER_ID:{user_id}) A telegram nincs összekötve")
                continue
            telegram_ids.append(telegram_id)
        return telegram_ids

    def __users_with_active_push_token(self, user_ids: list[UUID]) -> list[UUID]:
        if not user_ids:
            return []
        with SessionLocal() as Session:
            rows = Session.query(push_tokens_model.PushTokens.user_id).filter(
                push_tokens_model.PushTokens.user_id.in_(user_ids),
                push_tokens_model.PushTokens.is_active.is_(True),
            ).distinct().all()
        supported = {row[0] for row in rows}
        return [user_id for user_id in user_ids if user_id in supported]

    async def __telegramsendmessage(self, telegram_user_id: list[int]):
        for user_telegram_id in telegram_user_id:
            self.__telegramloadtemplate()
            self.telegramjson = self.__telegramrender(
                self.telegram_template_text["template_data"],
                context=self.message_obj.data)
            self.__telegramjsonaddnewline()
            data = self.__telegramgeneratestr()
            logger.info(ip=self.ip, e=f"(TELEGRAM_ID:{user_telegram_id}) Telegram üzenet elküldve.")
            await send_message_dm.TelegramSendMessageDM(recipient=user_telegram_id, data=data)()

    async def __email(self):
        if "mail" in self.types:
            if self.message_obj.mail_mode:
                if self.message_obj.mail_template_root is not None and self.message_obj.mail_template_file is not None:
                    mail_file_exits = self.__checkpath(
                        root=self.message_obj.mail_template_root,
                        filename=self.message_obj.mail_template_file)
                    if mail_file_exits:
                        if not self.recipients.mail:
                            return None
                        return await MailSend(message_obj=self.message_obj, recipients=self.recipients.mail)()
                    if not mail_file_exits:
                        raise FileAccessError(
                            ip=self.ip,
                            message=f"(USER_ID:{self.user_id}) Mail sablonfájl nem érhető el: "
                            f"{self.message_obj.mail_template_root}/{self.message_obj.mail_template_file}",
                        )
                else:
                    raise MissingPrerequisites(
                        ip=self.ip, message=f"(USER_ID:{
                            self.user_id}) Mail sablonfájl nem érhető el.")
            else:
                raise MissingPrerequisites(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) Mail értesítés nincs engedélyezve.")

    async def __push(self):
        if "push" in self.types:
            if self.message_obj.push_mode:
                if self.message_obj.push_template_root is not None and self.message_obj.push_template_file is not None:
                    push_file_exits = self.__checkpath(
                        root=self.message_obj.push_template_root,
                        filename=self.message_obj.push_template_file)
                    if push_file_exits:
                        push_user_ids = self.__users_with_active_push_token(self.recipients.push)
                        if push_user_ids:
                            return await PushSend(user_id=push_user_ids, root=self.message_obj.push_template_root, filename=self.message_obj.push_template_file, message_obj=self.message_obj)()
                    if not push_file_exits:
                        raise FileAccessError(
                            ip=self.ip,
                            message=f"(USER_ID:{
                                self.user_id}) Push sablonfájl nem érhető el: {
                                self.message_obj.push_template_root}/{
                                self.message_obj.push_template_file}"
                        )
                else:
                    raise MissingPrerequisites(
                        ip=self.ip, message=f"(USER_ID:{
                            self.user_id}) Push sablonfájl nem érhető el.")
            else:
                raise MissingPrerequisites(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) Push értesítés nincs engedélyezve.")

    async def __telegram(self):
        if "telegram" in self.types:
            if self.message_obj.telegram_mode:
                if self.message_obj.telegram_template_root is not None and self.message_obj.telegram_template_file is not None:
                    telegram_file_exits = self.__checkpath(
                        root=self.message_obj.telegram_template_root,
                        filename=self.message_obj.telegram_template_file)
                    if telegram_file_exits:
                        telegram_ids = self.__telegram_ids(self.recipients.telegram)
                        if telegram_ids:
                            await self.__telegramsendmessage(telegram_ids)
                    if not telegram_file_exits:
                        raise FileAccessError(
                            ip=self.ip,
                            message=f"(USER_ID:{self.user_id}) Telegram sablonfájl nem érhető el: "
                            f"{self.message_obj.telegram_template_root}/{self.message_obj.telegram_template_file}",
                        )
                else:
                    raise MissingPrerequisites(
                        ip=self.ip, message=f"(USER_ID:{
                            self.user_id}) Telegram sablonfájl nem érhető el.")
            else:
                raise MissingPrerequisites(
                    ip=self.ip, message=f"(USER_ID:{
                        self.user_id}) Telegram értesítés nincs engedélyezve.")
