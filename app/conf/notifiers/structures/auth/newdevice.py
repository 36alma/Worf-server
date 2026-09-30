from conf.notifiers.structures.base import BaseNotifier
from uuid import UUID


class NewDevice(BaseNotifier):
    Type = "NewDevice"
    category = "AUTH"
    user_configurable = False
    inbox_mode = True
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/AUTH/new_device"
    telegram_template_file = "new_device.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/AUTH/"
    mail_template_file = "newdevice.html"
    mail_subject = "Új eszköz hozzáadva"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/AUTH/"
    push_template_file = "new_device.json"
    description = "New device notification"

    def __init__(self, receiver_user_id: UUID, ip: str, device_type: str, fullname: str) -> None:
        self.ip = ip
        self.fullname = fullname
        self.device_type = device_type
        super().__init__(receiver_user_id)
