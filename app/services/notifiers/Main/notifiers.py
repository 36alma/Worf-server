from typing import Optional
from app.db.session import SessionLocal
from services.notifiers.structures import MessageOfType,base
from core import logger,config, UserNotFoundError, UserIsInactive, ValidationError,MissingPrerequisites, FileError,FileAccessError
from models import user_model
from services.notifiers.Mail import MailSend
from pathlib import Path
supported_types:list[str] = ["mail","push","telegram"]
class Notifiers():
    def __init__(self,ip:str,types:list[str],message_obj:base.BaseNotifier, access_token:Optional[str]):
        self.access_token = access_token
        self.ip = ip
        self.user_id = message_obj.receiver_user_id
        self.types= types 
        self.checkuser = self.__checkuserid()
        self.checktypes = self.__chechksupported_types()
        self.message_obj = message_obj


    def __call__(self):
        try:
            if self.checkuser and self.checktypes:
                while True:
                    if "mail" in self.types:
                        if self.message_obj.mail_mode == True:
                            mail_file_exits = self.__checkpath(root=self.message_obj.mail_template_root, filename=self.message_obj.mail_template_file)
                            if mail_file_exits:
                                MailSend(message_obj=self.message_obj)
                            if mail_file_exits == False:
                                raise FileAccessError(ip=self.ip,message="")
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Mail értesítés nincs engedélyezve.")
                    if "push" in self.types:
                        if self.message_obj.push_mode == True:
                            push_file_exits = self.__checkpath(root=self.message_obj.push_template_root,filename=self.message_obj.push_template_file)
                            if push_file_exits:
                                pass
                            if push_file_exits == False:
                                raise FileAccessError(ip=self.ip,message="")
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Push értesítés nincs engedélyezve.")
                    if "telegram" in self.types:
                        if self.message_obj.telegram_mode == True:
                            telegram_file_exits = self.__checkpath(root=self.message_obj.telegram_template_root,filename=self.message_obj.telegram_template_file)
                            if telegram_file_exits:
                                pass
                            if telegram_file_exits == False:
                                raise FileAccessError(ip=self.ip,message="")
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Telegram értesítés nincs engedélyezve.")
        except FileNotFoundError as e:
            raise FileError(ip=self.ip,message=f"(USER_ID:{self.user_id}) {e}") #TODO ez majd be kell fejzeni
    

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
                raise ValidationError(self.ip,f"(USER_ID:{self.user_id}) ")
        return True

    def __checkpath(self,root:str,filename:str) -> bool:
        file_path = Path.cwd() / root / filename
        return file_path.is_file()
    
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
                    raise UserIsInactive()
            else:
                raise UserNotFoundError()
        
    def __telegramid(self):
        if type(self.user_id) == str:
            user_telegram_id = self.__getusertelegramid(self.user_id)
            return user_telegram_id
        elif type(self.user_id) == list[str]:
            users_telegram_id:list[int] = []
            for user_id in self.user_id:
                telegram_id = self.__getusertelegramid(user_id)
                if type(telegram_id) == int:
                    users_telegram_id.append(telegram_id)
            return users_telegram_id