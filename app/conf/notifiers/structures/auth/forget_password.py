from conf.notifiers.structures.base import BaseNotifier
from core import config
from uuid import UUID


class ForgetPasswordNotifier(BaseNotifier):
    """
    Elfelejtett jelszó értesítő, amely e-mailben küldi ki a visszaállítási linket.
    Csatornák: csak e-mail (push/telegram kikapcsolva).
    Sablon: conf/templates/notifiers/MAIL/AUTH/forget_password/forget_password.html
    Tárgy: Jelszó visszaállító link.
    """
    Type = "ForgetPasswordNotifier"
    category = "AUTH"
    user_configurable = False
    inbox_mode = False
    telegram_mode = False
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "forget_password.html"
    mail_subject = "Jelszó visszaállító link"
    push_mode = False
    description = "Forget password notification"

    def __init__(self, receiver_user_id: UUID, token: str) -> None:
        """
        receiver_user_id: értesítendő felhasználó azonosítója.
        token: a visszaállító token, amelyből a link készül.
        url: összeállított jelszó-visszaállító link (https://DOMAIN/oauth/reset-password?reset_token=<token>).
        """
        self.receiver_user_id = receiver_user_id
        self.token = token
        self.url = f"https://{config.DOMAIN}/oauth/reset-password?reset_token={token}"
        super().__init__(receiver_user_id)
