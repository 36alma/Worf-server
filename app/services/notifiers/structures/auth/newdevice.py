from services.notifiers.structures.base import BaseNotifier
from typing import Any
class NewDevice(BaseNotifier):
    Type = "NEWDEVICE"
    telegram_mode = True
    telegram_template_root = ""
    telegram_template_file = ""
    mail_mode = True
    mail_template_root = ""
    mail_template_file = ""
    mail_subject = ""
    push_mode = True
    push_template_root = ""
    push_template_file = ""
    description = ""

    def __init__(self,receiver_user_id:str,data:dict[str,Any],ip:str,fullname:str) -> None:
        super().__init__(receiver_user_id,data)
        self.ip = ip
        self.fullname = fullname 