from app.core import config,MailConfigurationError
from logger import logger
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig

class Mailer():
    def __init__(self) -> None:
        if config.MAIL is True:
            self.MAIL_DRIVER = config.MAIL_DRIVER
            self.MAIL_HOST = config.MAIL_HOST
            self.MAIL_PORT = config.MAIL_PORT
            self.MAIL_USERNAME = config.MAIL_USERNAME
            self.MAIL_PASSWORD = config.MAIL_PASSWORD
            self.MAIL_ENCRYPTION = config.MAIL_ENCRYPTION
            self.MAIL_FROM_ADDRESS = config.MAIL_FROM_ADDRESS
            self.MAIL_FROM_NAME = config.MAIL_FROM_NAME
            if config.MAIL_DEBUG is True:
                logger.debug("Mailer inicializálva.")
        else:
            raise MailConfigurationError("A Mailer nincs konfigurálva, mivel a MAIL környezeti változó False értéken van.")
    
    def send_mail(self,to_address:str,subject:str,body:str) -> None:
        pass
