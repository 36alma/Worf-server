import aiosmtplib
import asyncio
from core import config
import json
from services.notifiers.structures.base import BaseNotifier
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
        self.smtp_client = aiosmtplib.SMTP(
            hostname=self.smtp_server,
            port=self.smtp_port,
            username=self.smtp_username,
            password=self.smtp_password,
            use_tls=True if self.smtp_encryption == "tls" else False
        )

    def __call__(self) -> Any:
        pass

    def __templateload__(self) ->None:
        with open(f"{self.template_root}/{self.template_file}", "r",encoding="utf-8") as file:
            self.template = json.load(file)

    def __templatedata__(self) ->None:
        for key,value in self.message_obj.data.items():
            self.template = self.template.replace(f"{{{{{key}}}}}", value)