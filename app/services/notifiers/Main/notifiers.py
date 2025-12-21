from typing import Any, Mapping, Optional, TypeAlias
from db.session import SessionLocal
from services.notifiers.structures import __all__ ,base
from core import logger,config, UserNotFoundError, UserIsInactive, ValidationError,MissingPrerequisites, FileError,FileAccessError,UserFeatureNotEnabledError,InvalidTokenError,FileFormatError
from models import user_model,push_tokens_model
from services.notifiers.Mail import MailSend
from services.notifiers.Push import PushSend
from services.telegram import send_message_dm
from pathlib import Path
import json
from jinja2 import Environment, StrictUndefined

JsonValue: TypeAlias = (
    str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
)
supported_types:list[str] = ["mail","push","telegram"]
class Notifiers():
    def __init__(self,ip:str|bool = False,*,types:list[str],message_obj:base.BaseNotifier, access_token:Optional[str]):
        self.access_token = access_token
        self.ip = ip
        self.user_id = message_obj.receiver_user_id
        self.types= types 
        self.message_obj = message_obj
        self.checkuser = self.__checkuserid()
        self.checktypes = self.__chechksupported_types()
        self.env = Environment(undefined=StrictUndefined)
        
    async def __call__(self):
        try:
            if self.checkuser and self.checktypes:
                if self.__checksupported_obj_types():
                    if "mail" in self.types:
                        if self.message_obj.mail_mode:
                            mail_file_exits = self.__checkpath(root=self.message_obj.mail_template_root, filename=self.message_obj.mail_template_file)
                            if mail_file_exits:
                                await MailSend(message_obj=self.message_obj)()
                            if mail_file_exits == False:
                                raise FileAccessError(
                                    ip=self.ip,
                                    message=f"(USER_ID:{self.user_id}) Mail sablonfájl nem érhető el: "
                                    f"{self.message_obj.mail_template_root}/{self.message_obj.mail_template_file}",
                                )
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Mail értesítés nincs engedélyezve.")
                    if "push" in self.types:
                        if self.message_obj.push_mode:
                            push_file_exits = self.__checkpath(root=self.message_obj.push_template_root,filename=self.message_obj.push_template_file)
                            if push_file_exits:
                                push_tokens: list[str] = []
                                for user_id in self.user_id:
                                    push_tokens.append(self.__getuserpushtoken(user_id))
                                push_respose = await PushSend(user_id=push_tokens,root=self.message_obj.push_template_root,filename=self.message_obj.push_template_file)()
                            if push_file_exits == False:
                                raise FileAccessError(
                                    ip=self.ip,
                                    message=f"(USER_ID:{self.user_id}) Push sablonfájl nem érhető el: "
                                    f"{self.message_obj.push_template_root}/{self.message_obj.push_template_file}",
                                )
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Push értesítés nincs engedélyezve.")
                    if "telegram" in self.types:
                        if self.message_obj.telegram_mode:
                            telegram_file_exits = self.__checkpath(root=self.message_obj.telegram_template_root,filename=self.message_obj.telegram_template_file)
                            if telegram_file_exits:
                                if self.__telegramtypecheck():
                                    await self.__telegramsendmessage(self.telegram_user_id)
                            if telegram_file_exits == False:
                                raise FileAccessError(
                                    ip=self.ip,
                                    message=f"(USER_ID:{self.user_id}) Telegram sablonfájl nem érhető el: "
                                    f"{self.message_obj.telegram_template_root}/{self.message_obj.telegram_template_file}",
                                )
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Telegram értesítés nincs engedélyezve.")

        except FileNotFoundError as e:
            missing_file = e.filename or str(e)
            logger.error(self.ip, f"(USER_ID:{self.user_id}) Missing file: {missing_file}")
            raise FileError(message=f"(USER_ID:{self.user_id}) Missing file: {missing_file}", ip=self.ip) from e
    

    def __checkuserid(self):
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active == True:
                    return True
                else:
                    raise UserIsInactive(ip=self.ip, message=f"(USER_ID:{self.user_id}) A felhasználó inaktív.")
            else:
                raise UserNotFoundError(ip=self.ip, message=f"(USER_ID:{self.user_id}) A felhasználó nem található.")

    def __chechksupported_types(self):
        for user_types in self.types:
            if user_types in supported_types:
                continue
            else:
                raise ValidationError(ip=self.ip,message=f"(USER_ID:{self.user_id}) ")
        return True

    def __checkpath(self,root:str,filename:str) -> bool:
        file_path = Path.cwd() / root / filename
        return file_path.is_file()
    
    def __checksupported_obj_types(self):
        if self.message_obj.Type in __all__:
            return True
        else:
            logger.error(ip=self.ip, e=f"(USER_ID:{self.user_id}) Nem támogatott értesítési objektum típus: {self.message_obj.Type}")
            raise ValidationError(ip=self.ip, message=f"(USER_ID:{self.user_id}) Nem támogatott értesítési objektum típus: {self.message_obj.Type}")

    def __getusertelegramid(self,user_id:str) -> int|None:
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
            if db_user:
                if db_user.is_active == True:
                    if db_user.telegram_id:
                        return db_user.telegram_id
                    else:
                        raise UserFeatureNotEnabledError(ip=self.ip,feature="telegram",message=f"(USER_ID:{self.user_id}) A felhasználónak nincs Telegram azonosítója.")
                else:
                    raise UserIsInactive(ip=self.ip,message=f"(USER_ID:{user_id}) A felhasználó inaktív.")
            else:
                raise UserNotFoundError(ip=self.ip,message=f"(USER_ID:{user_id}) A felhasználó nem található.")
        
    def __telegramid(self):
        users_telegram_id:list[int] = []
        for user_id in self.user_id:
            telegram_id = self.__getusertelegramid(user_id)
            if type(telegram_id) == int:
                users_telegram_id.append(telegram_id)
        return users_telegram_id

    def __getuserpushtoken(self,user_id:str):
        with SessionLocal() as Session:
            db_push_token = Session.query(push_tokens_model.PushTokens).filter(push_tokens_model.PushTokens.user_id == user_id).first()
            if db_push_token:
                if db_push_token.is_active == True:
                    return db_push_token.token
                else:
                    raise InvalidTokenError(ip=self.ip, message=f"(PUSH_TOKEN:{db_push_token.token}) A push token inaktív vagy visszavont.")
            else:
                raise UserNotFoundError(ip=self.ip,message=f"(USER_ID:{user_id}) A felhasználó nem található.")

    def __telegramloadtemplate(self):
        file_path:str = f"{self.message_obj.telegram_template_root}/{self.message_obj.telegram_template_file}"
        try:
            with open(file_path,"r",encoding="utf-8") as f:
                self.telegram_template_text = json.load(f)
                logger.debug(ip=self.ip,e=f"(FILE:{file_path}) Telegram sablon megnyitva.")
        except json.JSONDecodeError as e:
            logger.debug(ip=self.ip,e=f"(FILE:{file_path}) {e}")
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

    def __telegramrender(self,data:JsonValue,context:Mapping[str, Any]):
        rendered = self.__telegramrendervalue(data,context)
        return json.dumps(rendered,ensure_ascii=False,indent=2)

    def __telegramtypecheck(self):
        self.telegram_user_id = self.__telegramid()
        logger.debug(self.ip,e=self.telegram_user_id)
        if type(self.telegram_user_id) == list[int]:
            return True
        else:
            raise ValidationError(ip=self.ip,message=f"(USER_ID:{self.user_id}) Hibás telegram azonosító típus.")

    def __telegramjsonaddnewline(self):
        for row in self.telegramjson:
                row += "\n"
    def __telegramgeneratestr(self):
        return "".join(self.telegramjson)
    async def __telegramsendmessage(self,telegram_user_id:list[int]):
        for user_telegram_id in telegram_user_id:
            self.__telegramloadtemplate()
            self.telegramjson = self.__telegramrender(self.telegram_template_text["template_data"],context=self.message_obj.data)
            self.__telegramjsonaddnewline()
            data = self.__telegramgeneratestr()
            logger.info(ip=self.ip,e=f"(TELEGRAM_ID:{user_telegram_id}) Telegram üzenet elküldve.")
            await send_message_dm.TelegramSendMessageDM(recipient=user_telegram_id,data=data)()
        
    async def __email(self):
        if "mail" in self.types:
                        if self.message_obj.mail_mode:
                            mail_file_exits = self.__checkpath(root=self.message_obj.mail_template_root, filename=self.message_obj.mail_template_file)
                            if mail_file_exits:
                                await MailSend(message_obj=self.message_obj)()
                            if mail_file_exits == False:
                                raise FileAccessError(
                                    ip=self.ip,
                                    message=f"(USER_ID:{self.user_id}) Mail sablonfájl nem érhető el: "
                                    f"{self.message_obj.mail_template_root}/{self.message_obj.mail_template_file}",
                                )
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Mail értesítés nincs engedélyezve.")

    async def __push(self):
        if "push" in self.types:
            if self.message_obj.push_mode:
                push_file_exits = self.__checkpath(root=self.message_obj.push_template_root,filename=self.message_obj.push_template_file)
                if push_file_exits:
                    push_tokens: list[str] = []
                    for user_id in self.user_id:
                        push_tokens.append(self.__getuserpushtoken(user_id))
                    push_respose = await PushSend(user_id=push_tokens,root=self.message_obj.push_template_root,filename=self.message_obj.push_template_file)()
                if push_file_exits == False:
                    raise FileAccessError(
                        ip=self.ip,
                        message=f"(USER_ID:{self.user_id}) Push sablonfájl nem érhető el: "
                        f"{self.message_obj.push_template_root}/{self.message_obj.push_template_file}",
                    )
            else:
                raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Push értesítés nincs engedélyezve.")

    async def __telegram(self):
        if "telegram" in self.types:
                        if self.message_obj.telegram_mode:
                            telegram_file_exits = self.__checkpath(root=self.message_obj.telegram_template_root,filename=self.message_obj.telegram_template_file)
                            if telegram_file_exits:
                                if self.__telegramtypecheck():
                                    await self.__telegramsendmessage(self.telegram_user_id)
                            if telegram_file_exits == False:
                                raise FileAccessError(
                                    ip=self.ip,
                                    message=f"(USER_ID:{self.user_id}) Telegram sablonfájl nem érhető el: "
                                    f"{self.message_obj.telegram_template_root}/{self.message_obj.telegram_template_file}",
                                )
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Telegram értesítés nincs engedélyezve.")