import aiosmtplib
from core import config
from conf.notifiers.structures.base import BaseNotifier
from email.message import EmailMessage
from utils import GetUserEmail, GetUserIDFromEmail
from jinja2 import Environment, FileSystemLoader
from models import mail_log_model
from db.session import SessionLocal
from typing import Any
from core import logger
from core.logger import pii
from uuid import UUID
from jinja2 import select_autoescape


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

    def __init__(self, message_obj: BaseNotifier, recipients: list[UUID] | None = None,
                 addresses: list[str] | None = None) -> None:
        """
        Initialize the MailSend service with a notification message object.

        Args:
            message_obj: BaseNotifier instance containing email configuration,
                template paths, recipient IDs, subject, and template data.

            addresses: fix címzettek (pl. a fiók régi címe); ilyenkor nem a felhasználó mai címére megy.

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
        # A `Notifiers` a már szűrt (jogosult, nem leiratkozott) címzetteket adja át; enélkül az üzenet
        # összes címzettje kapja meg (visszafelé kompatibilis viselkedés).
        self.receiver: UUID | list[UUID] = recipients if recipients is not None else message_obj.receiver_user_id
        self.mail_subject = message_obj.mail_subject
        self.__loadtemplate()
        self.addresses = addresses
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
        if self.template_root is not None and self.template_file is not None:
            env = Environment(loader=FileSystemLoader(self.template_root),
                              autoescape=select_autoescape(["html", "xml"]))
            template = env.get_template(self.template_file)
            self.rendered_html = template.render(**self.message_obj.data)
        else:
            raise FileNotFoundError(
                f"A sablonfájl nem található. {self.template_root}/{self.template_file}")

    def __getuseremailbyid(self) -> None:
        """
        Retrieve email addresses for the recipient user ID(s).

        The email addresses are stored in self.email as a list. If no emails
        are found, self.email will be None.
        """
        if self.addresses is not None:
            self.email = self.addresses
            return
        email = GetUserEmail(self.receiver)()
        self.email = email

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
        results: list[dict[str, Any] | bool] = []
        if self.email is None:
            logger.error(False, {}, "Nincs címzett email cím.")
            return False

        port = self.smtp_port or 465
        use_tls = config.MAIL_USE_TLS
        start_tls = config.MAIL_START_TLS and not use_tls

        for r in self.email:
            msg = EmailMessage()
            logger.debug(True, {"email": pii(r)}, "Levél előkészítése egy címzettnek.")
            # Fallback to SMTP username like testmail.py if MAIL_FROM_ADDRESS is empty
            msg["From"] = self.smtp_from or self.smtp_username
            msg["To"] = r
            msg["Subject"] = self.mail_subject
            msg.set_content(self.rendered_html, subtype="html")
            with SessionLocal() as Session:
                user_id = GetUserIDFromEmail(r)
                if isinstance(user_id, UUID):
                    new_mail = mail_log_model.MailLog(
                        receiver_id=user_id, mail_type=self.message_obj.Type)
                    Session.add(new_mail)
                    Session.commit()
            try:
                logger.debug(
                    True,
                    {"host": self.smtp_server, "port": port, "tls": use_tls, "starttls": start_tls},
                    "SMTP kapcsolat beállításai.")
                # SECURITY FIX: VULN-005
                logger.debug(True, {}, "SMTP credentials configured for mail send.")
                response = await aiosmtplib.send(
                    msg,
                    hostname=self.smtp_server,
                    port=port,
                    username=self.smtp_username,
                    password=self.smtp_password,
                    use_tls=use_tls,
                    start_tls=start_tls,
                    timeout=30
                )
                results.append({"recipient": r, "response": response})
            except aiosmtplib.SMTPException as e:
                logger.mail(False, {"error_type": type(e).__name__, "error_message": str(e)}, "A levélküldési hiba.")
            except Exception as e:
                logger.error(False, {"error_type": type(e).__name__, "error_message": str(e)}, "A levélküldés sikertelen.")

        return results
