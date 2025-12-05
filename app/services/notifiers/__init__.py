from services.notifiers.structures import *
from services.notifiers.structures import __all__
from db.session import SessionLocal
from models import user_model 
from types import SimpleNamespace
import json
from services.Telegram import send_message_dm
import asyncio

class Notifiers():
    def __init__(self)->None:
        self.notification_platform = [
            "telegram",
            "email",
            "all"
        ]
        self.notification_type:list[str] = []
        for i in __all__:
            self.notification_type.append(str(i))

    def send(self,notification_type:str,notification_platform:str,user_id:str,obj:dict[str,str]):
        if notification_type in self.notification_type:
            if notification_platform in self.notification_platform:
                if notification_platform == "telegram":
                    with SessionLocal() as Session:
                        db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
                        if db_user:
                            if db_user.is_active == True:
                                if db_user.telegram_id != None:
                                    self.obj = SimpleNamespace(**obj)
                                    if self.obj.telegram_template_file:
                                        nodata_json = self.__loadTelegramjson__(self.obj.telegram_template_file)
                                        final_lines:list[str] = []
                                        for line in nodata_json["template_data"]:
                                            for key,value in obj.items():
                                                line = line.replace(f"{{{{{key}}}}}", value)
                                            final_lines.append(line)
                                        data = self.__createstr__(final_lines)
                                        dm = send_message_dm.SendMessageDM(db_user.telegram_id,data)
                                        asyncio.run(dm.main())
                                    else:
                                        #TODO HIBA LE KEZELEÉS 
                                        pass
                                else:
                                    pass
                            elif db_user.is_active == False:
                                # TODO HIBA LE KEZEÉS
                                pass
            elif notification_platform not in self.notification_platform:
                pass
            else:
                pass
        elif notification_type not in self.notification_type:
            pass
        else:
            pass
    def __createstr__(self,list:list[str]):
        return "\n".join(list)
        

    def __loadTelegramjson__(self,file_post:str):
        with open(f"templates/notifiers/TELEGRAM{file_post}","r",encoding="utf-8") as file:
            data = json.load(file)
        return data