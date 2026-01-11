import aiosmtplib
import asyncio
from core import config
from conf.notifiers.structures.base import BaseNotifier
from email.message import EmailMessage
from utils import GetUserEmail
from jinja2 import Environment, FileSystemLoader
from models import mail_log_model
from db.session import SessionLocal
from typing import Any
from core import logger
class MailSend():
    """
    Email sending service that handles template rendering and SMTP delivery.
    
    This class processes BaseNotifier message objects, renders HTML email templates
    using Jinja2, retrieves recipient email addresses by user ID, and sends emails
    via SMTP. Each email send is logged to the database for tracking purposes.
    
    Attributes:
        _message_obj (BaseNotifier): The notification message object containing
            template paths, subject, recipient IDs, and template data.
        smtp_server (str): SMTP server hostname from configuration.
        smtp_port (int): SMTP server port from configuration.
        smtp_username (str): SMTP authentication username from configuration.
        smtp_password (str): SMTP authentication password from configuration.
        smtp_encryption (str): SMTP encryption type (e.g., "tls") from configuration.
        smtp_from (str): Email address to send from, from configuration.
        template_root (str): Root directory path for email templates.
        template_file (str): Template filename to render.
        receiver (str | list[str]): User ID(s) of the email recipient(s).
        mail_subject (str): Subject line for the email.
        rendered_html (str): Rendered HTML content from the template.
        email (list[str] | None): List of recipient email addresses.
    
    Example:
        >>> message = SomeNotifierClass(
        ...     receiver_user_id="user-123",
        ...     mail_template_root="/templates",
        ...     mail_template_file="welcome.html",
        ...     mail_subject="Welcome!",
        ...     data={"name": "John"}
        ... )
        >>> mail_sender = MailSend(message)
        >>> results = await mail_sender()
    """
    def __init__(self, message_obj: BaseNotifier) -> None:
        """
        Initialize the MailSend service with a notification message object.
        
        Args:
            message_obj: BaseNotifier instance containing email configuration,
                template paths, recipient IDs, subject, and template data.
        
        The constructor automatically:
        - Loads SMTP configuration from environment/config
        - Extracts template and recipient information from message_obj
        - Renders the email template with provided data
        - Retrieves recipient email addresses by user ID
        """
        self._message_obj = message_obj
        self.smtp_server = config.MAIL_HOST
        self.smtp_port = config.MAIL_PORT
        self.smtp_username = config.MAIL_USERNAME
        self.smtp_password = config.MAIL_PASSWORD
        self.smtp_encryption = config.MAIL_ENCRYPTION
        self.smtp_from = config.MAIL_FROM_ADDRESS
        self.template_root = message_obj.mail_template_root
        self.template_file = message_obj.mail_template_file
        self.receiver = message_obj.receiver_user_id
        self.mail_subject = message_obj.mail_subject
        self.email_data = self.message_obj.__getattribute__("data")
        self.receiver_ids = self.__normalize_receiver_ids()
        self.__loadtemplate()
        self.__getuseremailbyid()


    @property
    def message_obj(self) -> BaseNotifier:
        return self._message_obj

    async def __call__(self) -> Any:
        """
        Make the class callable to send emails.
        
        Returns:
            list[dict[str, Any] | bool]: List of results, each containing:
                - "recipient": Email address of the recipient
                - "response": SMTP server response (tuple of status code and message)
        
        Note:
            This is an async method. Use 'await' when calling.
        """
        return await self.__send()

    def __loadtemplate(self) -> None:
        """
        Load and render the email template using Jinja2.
        
        The rendered HTML is stored in self.rendered_html. The template is rendered
        with the data dictionary from the message object.
        """
        if self.template_root != None and self.template_file != None:
            env = Environment(loader=FileSystemLoader(self.template_root))
            template = env.get_template(self.template_file)
            self.rendered_html = template.render(**self.email_data)
        else:
            raise FileNotFoundError(f"A sablonfájl nem található. {self.template_root}/{self.template_file}")

    def __normalize_receiver_ids(self) -> list[str]:
        """
        Normalize receiver ids to a list of string UUIDs for consistent handling/logging.
        """
        if isinstance(self.receiver, list):  # pyright: ignore[reportUnnecessaryIsInstance]
            return [str(r) for r in self.receiver]
        if self.receiver is None:
            return []
        return [str(self.receiver)]

    def __getuseremailbyid(self) -> None:
        """
        Retrieve email addresses for the recipient user ID(s).
        
        The email addresses are stored in self.email as a list. If no emails
        are found, self.email will be None.
        """
        email = GetUserEmail(self.receiver)
        result = email()
        if isinstance(result, str):
            self.email = [result]
        elif isinstance(result, list):
            self.email = result
        else:
            self.email = None

    async def __send(self):
        """
        Send emails to all recipients via SMTP.
        
        For each recipient email address:
        1. Creates an EmailMessage with rendered HTML content
        2. Logs the email attempt to the database
        3. Sends the email via SMTP using aiosmtplib
        4. Adds a small delay (0.2s) between sends to avoid rate limiting
        
        Returns:
            list[dict[str, Any] | bool]: List of results for each recipient:
                - "recipient": Email address that was sent to
                - "response": SMTP response tuple (status_code, message)
        
        Note:
            If self.email is None (no recipients found), returns an empty list.
        """
        results:list[dict[str,Any]|bool] = []
        if self.email != None:
            recipient_ids = self.receiver_ids
            recipient_emails = self.email

            # Align receiver ids with email list length to avoid mismatches.
            if len(recipient_ids) == 1 and len(recipient_emails) > 1:
                recipient_ids = recipient_ids * len(recipient_emails)
            elif len(recipient_ids) != len(recipient_emails):
                logger.warning(ip=False,e="A címzettek és email címek száma nem egyezik, az átfedés alapján küldök.")

            for receiver_id, r in zip(recipient_ids, recipient_emails):
                msg = EmailMessage()
                msg["From"] = self.smtp_from
                msg["To"] = r
                msg["Subject"] = self.mail_subject
                msg.set_content(self.rendered_html, subtype="html")
                await asyncio.sleep(0.2)
                with SessionLocal() as Session:
                    new_mail = mail_log_model.MailLog(receiver_id=receiver_id,mail_type=self.message_obj.Type)
                    Session.add(new_mail)
                    Session.commit()
                try:
                    response = await aiosmtplib.send(
                        msg,
                        hostname=self.smtp_server,
                        port=self.smtp_port,
                        username=self.smtp_username,
                        password=self.smtp_password, 
                        start_tls= True if self.smtp_encryption == "tls" else False,
                        recipients=r
                    )
                    results.append({"recipient": r, "response": response})

                except Exception as e:
                    logger.error(ip=False,e=f"A levélküldés sikertelen. {e}")
            return results
        else:
            logger.error(False,e=f"Nincs címzett email cím.")
            return False
        
