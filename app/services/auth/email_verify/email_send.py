from jinja2 import Environment, FileSystemLoader
from core import config,logger
from conf.notifiers.structures.auth.email_verify import EmailVerify
import pathlib
import os
class EmailSend():
    def __init__(self,ip:str,user_id:str,message_obj:EmailVerify):
        self.ip = ip
        self.user_id = user_id
        self.message_obj = message_obj
    def __call__(self):
        pass

    def __checkpath(self,root:str,filename:str):
        file_path = pathlib.Path(root) / filename
        if file_path.exists():
            return True
        else:
            raise FileNotFoundError(f"A sablonfájl nem található. {root}/{filename}")
    def __loadtemplate(self):
        if self.message_obj.mail_template_root != None and self.message_obj.mail_template_file != None:
            if self.__checkpath(root=self.message_obj.mail_template_root, filename=self.message_obj.mail_template_file):
