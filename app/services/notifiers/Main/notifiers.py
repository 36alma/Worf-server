from app.db.session import SessionLocal
from services.notifiers.structures import MessageOfType,base
from core import logger,config, UserNotFoundError, UserIsInactive, ValidationError,MissingPrerequisites
from models import user_model
from services.notifiers.Mail import MailSend
supported_types:list[str] = ["mail","push","telegram"]
class Notifiers():
    def __init__(self,ip:str,types:list[str],message_obj:base.BaseNotifier):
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
                            
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Mail értesítés nincs engedélyezve.")
                    if "push" in self.types:
                        if self.message_obj.push_mode == True:
                            pass
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Push értesítés nincs engedélyezve.")
                    if "telegram" in self.types:
                        if self.message_obj.telegram_mode == True:
                            pass
                        else:
                            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Telegram értesítés nincs engedélyezve.")
        except FileNotFoundError     
        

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
