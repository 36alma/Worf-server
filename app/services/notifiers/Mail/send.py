import aiosmtplib
import asyncio
from core import config
import json
from services.notifiers.structures.base import BaseNotifier
from email.message import EmailMessage
from utils import GetUserEmail
import time
from jinja2 import Environment, FileSystemLoader
class MailSend():
    def __init__(self,message_obj:BaseNotifier) -> None:
        self.smtp_server = config.MAIL_HOST
        self.smtp_port = config.MAIL_PORT
        self.smtp_username = config.MAIL_USERNAME
        self.smtp_password = config.MAIL_PASSWORD
        self.smtp_encryption = config.MAIL_ENCRYPTION
        self.smtp_from = config.MAIL_FROM_ADDRESS
        self.template_root = message_obj.mail_template_root
        self.template_file = message_obj.mail_template_file
        self.receiver = message_obj.receiver_user_id
        self.mail_subject = message_obj
        self.__loadtemplate__()
        self.__getuseremailbyid__()


    @property
    def message_obj(self) -> BaseNotifier:
        return self.message_obj

    def __call__(self) -> Any:
        

    def __loadtemplate__(self) ->None:
        env = Environment(loader=FileSystemLoader(self.template_root))
        template = env.get_template(self.template_file)
        self.rendered_html = template.render(self.message_obj.data)
    
    def __getuseremailbyid__(self) -> None:
        email = GetUserEmail(self.receiver)
        self.email = email()

    async def __send__(self):
        if self.email != None:
            for r in self.email:
                msg = EmailMessage()
                msg["From"] = self.smtp_from
                msg["To"] = r
                msg["Subject"] = self.mail_subject
                msg["Body"] = self.rendered_html
                time.sleep(0.2)
                await aiosmtplib.send(
                    msg,
                    hostname=self.smtp_server,
                    port=self.smtp_port,
                    username=self.smtp_username,
                    password=self.smtp_password, 
                    start_tls= True if self.smtp_encryption == "tls" else False,
                    recipients=r
                )
