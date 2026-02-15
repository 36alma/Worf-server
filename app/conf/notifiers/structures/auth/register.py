from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID

class RegisterNotifier(BaseNotifier):
    Type = "RegisterNotifier"
    Broadcast_notification = False
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "register.html"
    description = "Register notification"
    
    def __init__(self, receiver_user_id: UUID | list[UUID],fullname:str) -> None:
        self.fullname = fullname
        super().__init__(receiver_user_id)
